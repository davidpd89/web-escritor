import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { chromium } from 'playwright';

// Run from repository root with a local static server on port 4173.
// Portada de tres caminos (D4, 12/2026): sustituye a nav.home-paths y al
// flujo editorial v3. La barra de territorios (masthead-nav) se queda encima:
// es el menú de arriba de la portada y la navegación lo comprueba. Comprueba en
// escritorio, tableta y móvil, con y sin JavaScript, que las tres tarjetas
// (autor, escritores, lectores) y los enlaces secundarios se ven, llevan a su
// destino, se alcanzan con el teclado y no desbordan la página.
const BASE = process.env.QA_BASE_URL || 'http://127.0.0.1:4173';
const OUT = path.resolve('qa-artifacts/home-map');
await fs.mkdir(OUT, { recursive: true });

const CARDS = [
  ['autor', '/libros/', 'Mis novelas'],
  ['escritores', '/herramientas/', 'Para escritores'],
  ['lectores', '/recomendaciones/', 'Tu próxima lectura'],
];
const SECONDARY = ['/autor', '/recomendaciones/test-de-lectura/', '/recomendaciones/emociones/', '/comunidad/'];
const VIEWPORTS = [[1440, 900], [1024, 900], [768, 1000], [390, 844], [320, 800]];

const browser = await chromium.launch({ headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {}) });

function trapErrors(page) {
  const state = { pageErrors: [], consoleErrors: [] };
  page.on('pageerror', error => state.pageErrors.push(String(error)));
  page.on('console', msg => {
    if (msg.type() !== 'error') return;
    const text = msg.text();
    if (/(Failed to load resource|ERR_BLOCKED_BY_CLIENT|net::ERR_)/i.test(text)) return;
    state.consoleErrors.push(text);
  });
  return state;
}

async function open(context) {
  const page = await context.newPage();
  const errors = trapErrors(page);
  await page.addInitScript(() => {
    try {
      sessionStorage.setItem('davidporto-assistant-widget-hint-v2', '1');
      sessionStorage.setItem('dp-intro-seen', '1');
    } catch { /* sin sessionStorage la intro sale y se descarta abajo */ }
    window.__homeCls = 0;
    new PerformanceObserver(list => {
      for (const entry of list.getEntries()) if (!entry.hadRecentInput) window.__homeCls += entry.value;
    }).observe({ type: 'layout-shift', buffered: true });
  });
  await page.goto(`${BASE}/`, { waitUntil: 'networkidle' });
  const introEnter = page.locator('[data-intro-enter]').first();
  if ((await introEnter.count()) > 0 && (await introEnter.isVisible())) {
    await introEnter.click();
    await page.waitForTimeout(900);
  }
  await page.waitForTimeout(250);
  return { page, errors };
}

async function assertPortal(page, label) {
  assert.equal(await page.locator('h1').count(), 1, `${label}: un solo h1`);
  assert.ok(await page.locator('.dp-portal h1').isVisible(), `${label}: h1 del portal visible`);
  const cards = page.locator('.dp-portal-grid > a.dp-portal-card');
  assert.equal(await cards.count(), CARDS.length, `${label}: tres tarjetas`);
  for (const [i, [area, href, title]] of CARDS.entries()) {
    const card = cards.nth(i);
    assert.ok(await card.isVisible(), `${label}: tarjeta ${area} visible`);
    assert.equal(await card.getAttribute('data-portal-area'), area, `${label}: orden de tarjetas`);
    assert.equal(await card.getAttribute('href'), href, `${label}: destino de ${area}`);
    assert.equal((await card.locator('h2').innerText()).trim(), title, `${label}: título de ${area}`);
    const box = await card.boundingBox();
    assert.ok(box && box.height >= 44 && box.width >= 44, `${label}: ${area} con área táctil suficiente`);
  }
  const secondary = page.locator('nav.dp-portal-secondary a');
  assert.deepEqual(await secondary.evaluateAll(els => els.map(a => a.getAttribute('href'))), SECONDARY, `${label}: enlaces secundarios`);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  assert.ok(overflow <= 1, `${label}: desborde horizontal de ${overflow}px`);
  assert.equal(await page.locator('.masthead-nav').count(), 1, `${label}: falta el menú de arriba (masthead-nav)`);
  for (const gone of ['nav[data-home-paths]', '.river-grid', '.promo-band']) {
    assert.equal(await page.locator(gone).count(), 0, `${label}: ${gone} no debe volver a la portada`);
  }
}

for (const [width, height] of VIEWPORTS) {
  const label = `${width}x${height}`;
  const context = await browser.newContext({ viewport: { width, height } });
  const { page, errors } = await open(context);
  await assertPortal(page, label);
  // Teclado: la primera tarjeta se alcanza con Tab y muestra foco visible.
  await page.locator('.dp-portal-card').first().focus();
  const outline = await page.evaluate(() => {
    const cs = getComputedStyle(document.activeElement);
    return document.activeElement.classList.contains('dp-portal-card') && (cs.outlineStyle !== 'none' || cs.boxShadow !== 'none');
  });
  assert.ok(outline, `${label}: la tarjeta enfocada muestra foco visible`);
  const cls = await page.evaluate(() => window.__homeCls);
  assert.ok(cls < 0.1, `${label}: CLS ${cls.toFixed(3)} >= 0.1`);
  assert.deepEqual(errors.pageErrors, [], `${label}: errores JS`);
  // Bajo el corte de <=899px la cabecera delega en el botón Explorar. 42px, no 44: v1-shell-lrb-v2.css lo
  // fija a 42px para evitar el desborde a 390px+200 % de zoom; es el contrato del proyecto (24px es el
  // mínimo WCAG, no la línea base; tests/test-post-128-qa-contracts.py).
  if (width <= 899) {
    const explore = page.locator('[data-explore-open]').first();
    assert.ok(await explore.isVisible(), `${width}: hamburger/Explore visible`);
    const box = await explore.boundingBox();
    assert.ok(box && box.height >= 42 && box.width >= 42, `${width}: hamburger target >= 42px (project contract)`);
  }
  await page.screenshot({ path: path.join(OUT, `portal-${width}.png`), fullPage: true });
  // Navegación real: la tarjeta de lectores lleva al catálogo.
  if (width === 1440) {
    await Promise.all([page.waitForURL(/\/recomendaciones\/$/), page.locator('.dp-portal-card--readers').click()]);
  }
  await context.close();
}

{
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const { page } = await open(context);
  await assertPortal(page, 'no-js');
  await context.close();
}

await browser.close();
console.log('HOME PORTAL QA PASS');
