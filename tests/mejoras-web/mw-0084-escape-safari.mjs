import assert from 'node:assert/strict';
import { webkit } from 'playwright';

// MW-0084: un submenú abierto con CLIC se cierra con Escape también en WebKit (no enfoca botones al hacer clic).
const origin = process.env.SITE_ORIGIN;
assert.ok(origin, 'SITE_ORIGIN debe apuntar al servidor local del repositorio');
const browser = await webkit.launch({ headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
  await page.addInitScript(() => { try { sessionStorage.setItem('dp-intro-seen', '1'); } catch (e) {} });
  await page.goto(`${origin.replace(/\/$/, '')}/`, { waitUntil: 'load', timeout: 20000 });
  const trigger = page.locator('.masthead-nav__item > .masthead-nav__submenu-trigger').first();
  await trigger.click();
  assert.equal(await trigger.getAttribute('aria-expanded'), 'true');
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);
  assert.equal(await trigger.getAttribute('aria-expanded'), 'false', 'Escape cierra el submenú abierto con clic');
  console.log('PASS MW-0084');
} finally {
  await browser.close();
}
