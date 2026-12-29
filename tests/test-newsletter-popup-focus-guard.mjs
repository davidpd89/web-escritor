// El popup de newsletter no debe abrirse (ni robar el foco) mientras la persona usa filtros, buscador o paginación.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const guia = readFileSync(path.join(ROOT, 'assets', 'guia-web.js'), 'utf8');
const popup = readFileSync(path.join(ROOT, 'assets', 'newsletter-popup.js'), 'utf8');
assert.match(popup, /function userIsInteracting\(\)/);
assert.match(popup, /if \(userIsInteracting\(\)\) return false;/);

// Playwright vive en el checkout principal (los worktrees ligeros no tienen node_modules).
function cargar() {
  for (const base of [ROOT, path.resolve(ROOT, '..', '..')]) {
    try { return createRequire(path.join(base, 'package.json'))('playwright'); } catch { /* siguiente */ }
  }
  return null;
}
const playwright = cargar();
if (!playwright) { console.log('ok (solo contrato de código: sin playwright)'); process.exit(0); }

const html = `<!doctype html><html lang="es"><body style="height:4000px">
<form data-catalogue-filters><input id="q" type="search"></form>
<nav class="catalogue-pagination"><a id="next" href="#x">Siguiente</a></nav>
<button id="plain">Otro</button></body></html>`;
const stubs = `window.scheduleTask=(f)=>f();window.postNewsletter=async()=>({});window.isValidNewsletterEmail=()=>true;
window.installNewsletterHoneypot=()=>{};window.honeypotValue=()=>'';window.newsletterErrorMessage=(m)=>m;`;

let browser;
try {
  for (const opts of [{ headless: true }, { headless: true, channel: 'msedge' }, { headless: true, channel: 'chrome' }]) {
    try { browser = await playwright.chromium.launch(opts); break; } catch { /* siguiente navegador */ }
  }
  if (!browser) { console.log('ok (solo contrato de código: sin navegador)'); process.exit(0); }
  const page = await browser.newPage();
  await page.route('https://davidportodiaz.com/**', (route) => route.fulfill({ contentType: 'text/html', body: html }));
  await page.goto('https://davidportodiaz.com/recomendaciones/');
  await page.addScriptTag({ content: stubs });
  await page.addScriptTag({ content: popup });
  const abre = async () => {
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    await page.evaluate(() => window.dispatchEvent(new Event('scroll')));
    return page.evaluate(() => Boolean(document.querySelector('dialog[open]')));
  };
  for (const sel of ['#q', '#next']) {
    await page.focus(sel);
    assert.equal(await abre(), false, `no debe abrirse con el foco en ${sel}`);
    assert.equal(await page.evaluate(() => document.activeElement.id), sel.slice(1), 'el foco no se mueve');
  }
  await page.focus('#plain');
  await page.evaluate(() => document.activeElement.blur());
  assert.equal(await abre(), true, 'sin foco en controles del catálogo se abre como antes');
  // Tras pasar de página el foco va al título: el aviso tampoco debe tapar «Siguiente» al volver a bajar.
  await page.reload();
  await page.evaluate(() => localStorage.clear());
  await page.addScriptTag({ content: stubs });
  await page.addScriptTag({ content: popup });
  await page.evaluate(() => { document.querySelector('#next').click(); document.activeElement.blur(); });
  assert.equal(await abre(), false, 'no debe abrirse por bajar la página después de usar la paginación');
  // Con la guía abierta (Driver.js) el modal la dejaba inerte y ningún botón respondía: atrapado en el móvil (29/12).
  await page.reload();
  await page.evaluate(() => localStorage.clear());
  await page.addScriptTag({ content: stubs });
  await page.addScriptTag({ content: popup });
  await page.evaluate(() => document.documentElement.setAttribute('data-guia-abierta', ''));
  assert.equal(await abre(), false, 'no debe abrirse encima de la guía');
  await page.evaluate(() => document.documentElement.removeAttribute('data-guia-abierta'));
  assert.equal(await abre(), false, 'ni al cerrarla, por el desplazamiento que hizo la guía');
  // La guía de verdad: pone la marca, la quita al cerrarse y se retira sola si se abre cualquier ventana modal.
  await page.route('**/assets/**', (route) => route.fulfill({ path: path.join(ROOT, new URL(route.request().url()).pathname) }));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await page.evaluate(() => {
    document.body.innerHTML = '<main id="main"><h1>Prueba</h1><form data-catalogue-filters><input data-filter="q" type="search"></form>'
      + '<nav class="section-context">Otras formas</nav></main><dialog id="otra"><button onclick="this.parentNode.close()">Cerrar</button></dialog>';
  });
  await page.addScriptTag({ content: guia });
  await page.evaluate((ancla) => { location.hash = ancla; }, guia.match(/ANCLA = '([^']+)'/)[1]);
  const abierta = () => page.evaluate(() => [document.documentElement.hasAttribute('data-guia-abierta'), Boolean(document.querySelector('.driver-popover'))]);
  await page.waitForSelector('.driver-popover');
  assert.deepEqual(await abierta(), [true, true], 'la guía avisa de que está abierta');
  await page.evaluate(() => document.querySelector('#otra').showModal());
  await page.waitForFunction(() => !document.querySelector('.driver-popover'), null, { timeout: 5000 });
  assert.deepEqual(await abierta(), [false, false], 'una ventana modal retira la guía y su marca');
  await page.click('#otra button', { timeout: 3000 });
  assert.equal(await page.evaluate(() => document.querySelector('#otra').open), false, 'los botones de la ventana responden');
  console.log('ok');
} finally {
  if (browser) await browser.close();
}
