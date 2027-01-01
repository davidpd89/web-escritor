import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const ORIGIN = process.env.QA_ORIGIN || process.env.QA_BASE_URL || 'http://127.0.0.1:4173';
const OUT = process.env.QA_OUT || 'qa-artifacts/herramientas-hub';
fs.mkdirSync(OUT, { recursive: true });

const BLUE = 'rgb(29, 79, 150)';
const WHITE = 'rgb(255, 255, 255)';

const viewports = [
  ['wide-1728', 1728, 1000],
  ['desktop-1440', 1440, 1000],
  ['desktop-1280', 1280, 800],
  ['tablet-1024', 1024, 768],
  ['layout-901', 901, 800],
  ['layout-900', 900, 800],
  ['tablet-768', 768, 1024],
  ['tablet-767', 767, 900],
  ['mid-640', 640, 900],
  ['mobile-390', 390, 844],
  ['mobile-389', 389, 844],
  ['mobile-360', 360, 800],
  ['mobile-320', 320, 900],
];

// [pastilla, herramientas visibles, grupos visibles]
const filterContract = [
  ['revisar', 8, 1],
  ['estructura', 3, 1],
  ['publicar', 8, 1],
  ['leer', 3, 1],
  ['all', 22, 4],
];

const columns = value => (value === 'none' ? 0 : value.split(' ').filter(Boolean).length);
const style = (locator, prop) => locator.evaluate((el, p) => getComputedStyle(el)[p], prop);

async function assertVisible(page, name, tools, sections) {
  assert.equal(await page.locator('[data-tool]:visible').count(), tools, `${name}: número incorrecto de herramientas`);
  assert.equal(await page.locator('[data-tool-section]:visible').count(), sections, `${name}: número incorrecto de grupos`);
  assert.equal(
    (await page.locator('[data-tool-count]').textContent()).trim(),
    `${tools} ${tools === 1 ? 'herramienta' : 'herramientas'}`,
    `${name}: el recuento que oye el lector de pantalla no coincide`,
  );
}

async function assertFinder(page, name) {
  for (const [filter, tools, sections] of filterContract) {
    const button = page.locator(`.tool-filters button[data-filter="${filter}"]`);
    await button.click();
    assert.equal(await button.getAttribute('aria-pressed'), 'true', `${name}: ${filter} no queda activo`);
    assert.equal(await page.locator('.tool-filters [aria-pressed="true"]').count(), 1, `${name}: hay más de una pastilla activa`);
    await assertVisible(page, `${name}/${filter}`, tools, sections);
  }

  // Buscar mira en todas, aunque haya una pastilla puesta, y no distingue tildes ni mayúsculas.
  const search = page.locator('[data-tool-search]');
  await page.locator('.tool-filters button[data-filter="revisar"]').click();
  await search.fill('CALENDARIO');
  assert.ok(await page.locator('[data-tool]:visible', { hasText: 'calendario' }).count() >= 1, `${name}: «calendario» no encuentra su herramienta`);
  await search.fill('dialogo');
  assert.ok(await page.locator('[data-tool]:visible', { hasText: 'diálogo' }).count() >= 2, `${name}: «dialogo» sin tilde no encuentra las de diálogo`);
  await search.fill('zzzz');
  await assertVisible(page, `${name}/sin resultados`, 0, 0);
  assert.ok(await page.locator('[data-tool-empty]').isVisible(), `${name}: una búsqueda sin resultados se queda en blanco`);
  await search.fill('');
  await assertVisible(page, `${name}/buscador vacío`, 22, 4);
  assert.ok(!(await page.locator('[data-tool-empty]').isVisible()), `${name}: el aviso de sin resultados no se quita`);
}

const browser = await chromium.launch({ headless: true });
const failures = [];
const measurements = [];

try {
  for (const [name, width, height] of viewports) {
    const context = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' });
    await context.addInitScript(() => {
      try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {}
    });
    const page = await context.newPage();

    try {
      const response = await page.goto(`${ORIGIN}/herramientas/`, { waitUntil: 'load', timeout: 20000 });
      assert.ok(response?.ok(), `${name}: /herramientas/ no carga`);
      await page.evaluate(() => document.fonts?.ready);

      assert.equal(await page.locator('html').getAttribute('data-editorial-context'), 'herramientas', `${name}: contexto Herramientas perdido`);
      assert.equal(await page.locator('main#contenido').getAttribute('data-family'), 'tools-hub', `${name}: familia tools-hub perdida`);
      assert.equal(await page.locator('link[rel="canonical"]').getAttribute('href'), 'https://davidportodiaz.com/herramientas/', `${name}: canonical alterado`);
      assert.equal(await page.locator('link[href^="/assets/herramientas-index.css"]').count(), 1, `${name}: hoja exclusiva no cargada`);
      assert.equal(await page.locator('h1').count(), 1, `${name}: H1 no único`);
      assert.equal(await page.locator('.section-context [aria-current="page"]').getAttribute('href'), '/herramientas/', `${name}: contexto no marca el índice`);
      assert.notEqual(await style(page.locator('.header-search'), 'display'), 'none', `${name}: Asistente de la cabecera no disponible`);

      assert.equal(await page.locator('[data-tool]').count(), 22, `${name}: el índice no conserva 22 herramientas`);
      assert.equal(await page.locator('.tool-filters button[data-filter]').count(), filterContract.length, `${name}: pastillas alteradas`);
      assert.equal(await page.locator('#directorios .hta-tarjeta').count(), 2, `${name}: directorios alterados`);
      assert.equal(await page.locator('#metodo').count(), 1, `${name}: falta la nota de privacidad`);
      assert.equal(await page.locator('.hta-tarjeta:not(:has(svg.hta-icono))').count(), 0, `${name}: hay tarjetas sin icono`);

      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      assert.ok(overflow <= 1, `${name}: desborde horizontal de ${overflow}px`);

      assert.equal(await style(page.locator('h1'), 'color'), BLUE, `${name}: el título no usa el azul de la web`);
      const active = page.locator('.tool-filters button[data-filter="all"]');
      assert.equal(await style(active, 'backgroundColor'), BLUE, `${name}: la pastilla activa no usa el azul`);
      assert.equal(await style(active, 'color'), WHITE, `${name}: la pastilla activa pierde contraste`);

      const toolColumns = columns(await style(page.locator('[data-grupo="revisar"] .hta-rejilla'), 'gridTemplateColumns'));
      const threeColumns = columns(await style(page.locator('[data-grupo="estructura"] .hta-rejilla'), 'gridTemplateColumns'));
      assert.equal(toolColumns, width > 1100 ? 4 : width > 640 ? 2 : 1, `${name}: columnas del grupo grande`);
      assert.equal(threeColumns, width > 900 ? 3 : 1, `${name}: columnas del grupo de tres`);

      // Toda la tarjeta se puede tocar: su esquina inferior abre la herramienta.
      const opens = await page.locator('[data-tool]').first().evaluate(card => {
        card.scrollIntoView({ block: 'center' });
        const box = card.getBoundingClientRect();
        return document.elementFromPoint(box.left + 12, box.bottom - 12)?.closest('a')?.getAttribute('href') || '';
      });
      assert.equal(opens, await page.locator('[data-tool] h3 a').first().getAttribute('href'), `${name}: la tarjeta entera no abre la herramienta`);

      await assertFinder(page, name);
      measurements.push({ name, width, height, overflow, toolColumns, threeColumns });

      await page.evaluate(() => {
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
        window.scrollTo(0, 0);
      });
      await page.screenshot({ path: path.join(OUT, `herramientas-index-${name}.png`), fullPage: true });
    } catch (error) {
      failures.push({ viewport: name, width, height, error: error instanceof Error ? error.message : String(error) });
    } finally {
      await context.close();
    }
  }

  const isolationContext = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' });
  const isolationPage = await isolationContext.newPage();
  try {
    const response = await isolationPage.goto(`${ORIGIN}/herramientas/manuscrito/`, { waitUntil: 'domcontentloaded', timeout: 20000 });
    assert.ok(response?.ok(), 'aislamiento: /herramientas/manuscrito/ no carga');
    assert.equal(await isolationPage.locator('link[href^="/assets/herramientas-index.css"]').count(), 0, 'aislamiento: la hoja del índice se carga en una herramienta');
    const token = await isolationPage.locator('html').evaluate(el => getComputedStyle(el).getPropertyValue('--hta-azul').trim());
    assert.equal(token, '', 'aislamiento: los estilos del índice llegan a una herramienta');
  } catch (error) {
    failures.push({ viewport: 'tool-isolation', width: 1280, height: 800, error: error instanceof Error ? error.message : String(error) });
  } finally {
    await isolationContext.close();
  }
} finally {
  await browser.close();
}

fs.writeFileSync(
  path.join(OUT, 'herramientas-index-design-report.json'),
  `${JSON.stringify({ route: '/herramientas/', viewports, measurements, filterContract, failures }, null, 2)}\n`,
);

assert.deepEqual(failures, [], `Índice de Herramientas, fallos de diseño:\n${JSON.stringify(failures, null, 2)}`);
console.log(`herramientas-index-design-browser: PASS (${viewports.length} anchos + aislamiento)`);
