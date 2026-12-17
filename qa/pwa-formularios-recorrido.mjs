// Recorrido de lector real: PWA (service worker, manifest, offline), consentimiento y formularios.
// Uso: node qa/pwa-formularios-recorrido.mjs [local|publicada] [informe.json]
// La base se elige entre dos valores fijos; el informe se escribe siempre dentro de qa-artifacts/.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const modo = process.argv[2] ?? 'local';
if (!Object.hasOwn(BASES, modo)) throw new Error('Base no permitida: usa local o publicada');
const BASE = BASES[modo];
const nombreInforme = path.basename(process.argv[3] ?? `pwa-formularios-${modo}.json`);
if (['', '.', '..'].includes(nombreInforme)) throw new Error('Nombre de informe no valido');
fs.mkdirSync('qa-artifacts', { recursive: true });
const informe = path.join('qa-artifacts', nombreInforme);

const fallos = [];
const nota = (zona, msg) => { fallos.push({ zona, msg }); console.log(`FALLO [${zona}] ${msg}`); };

function paginasLocales() {
  const out = ['/'];
  for (const e of fs.readdirSync(ROOT, { withFileTypes: true })) {
    if (e.isDirectory() && !e.name.startsWith('.') && !['node_modules', 'assets', 'data', 'tests', 'qa', 'scripts', 'docs', 'schemas', 'migrations', 'workers', 'config', 'research', 'ai', 'bots', 'experimentos', 'video-ios-test', 'qa-artifacts', 'artifacts'].includes(e.name)
      && fs.existsSync(path.join(ROOT, e.name, 'index.html'))) out.push(`/${e.name}/`);
    if (e.isFile() && e.name.endsWith('.html') && !['404.html', 'index.html'].includes(e.name)) out.push(`/${e.name}`);
  }
  return out;
}

async function fichasPublicadas(n) {
  const xml = await (await fetch(`${BASE}/sitemap-libros-a.xml`)).text();
  const locs = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  const paso = Math.max(1, Math.floor(locs.length / n));
  return locs.filter((_, i) => i % paso === 0).slice(0, n).map((u) => new URL(u).pathname);
}

const browser = await chromium.launch();
try {
  const ctx = await browser.newContext({ deviceScaleFactor: 1, viewport: { width: 1280, height: 800 } });
  await ctx.addInitScript(() => { try { sessionStorage.setItem('dp-intro-seen', '1'); localStorage.setItem('nl-subscribed', '1'); } catch {} });
  const page = await ctx.newPage();
  let actual = '';
  page.on('console', (m) => { if (m.type() === 'error') nota('consola', `${actual}: ${m.text().slice(0, 200)}`); });
  page.on('pageerror', (e) => nota('excepcion', `${actual}: ${String(e).slice(0, 200)}`));
  page.on('response', (r) => { if (r.status() >= 400 && new URL(r.url()).origin === new URL(BASE).origin) nota('http', `${actual}: ${r.status()} ${r.url()}`); });

  // 1. Manifest y service worker
  actual = '/';
  await page.goto(BASE + '/', { waitUntil: 'load' });
  const manifestHref = await page.locator('link[rel=manifest]').getAttribute('href');
  const manifest = await (await ctx.request.get(new URL(manifestHref, BASE).href)).json();
  for (const ic of manifest.icons ?? []) {
    const r = await ctx.request.get(new URL(ic.src, BASE).href);
    if (!r.ok()) nota('manifest', `icono ${ic.src} -> ${r.status()}`);
  }
  for (const s of manifest.shortcuts ?? []) {
    const r = await ctx.request.get(new URL(s.url, BASE).href);
    if (!r.ok()) nota('manifest', `atajo ${s.url} -> ${r.status()}`);
  }
  if (!new URL(manifest.start_url, BASE).pathname.startsWith(manifest.scope)) nota('manifest', 'start_url fuera de scope');
  const sw = await page.evaluate(async () => {
    if (!('serviceWorker' in navigator)) return { ok: false, why: 'sin API' };
    const reg = await Promise.race([navigator.serviceWorker.ready, new Promise((r) => setTimeout(() => r(null), 8000))]);
    return { ok: !!reg, scope: reg?.scope, caches: await caches.keys() };
  });
  console.log('SW:', JSON.stringify(sw));
  if (!sw.ok) nota('sw', 'el service worker no llega a estar listo en 8 s');

  // Offline: una pagina ya visitada y otra nueva deben acabar en un documento util, no en error de Chrome
  await page.reload({ waitUntil: 'load' });
  await ctx.setOffline(true);
  const destinoOffline = '/cuaderno/';
  actual = `offline ${destinoOffline}`;
  try {
    await page.goto(BASE + destinoOffline, { waitUntil: 'domcontentloaded', timeout: 8000 });
    const texto = (await page.locator('body').innerText()).slice(0, 300);
    if (!/sin conexi|offline|no hay conexi/i.test(texto)) nota('offline', `sin red la pagina no muestra aviso de conexion: ${JSON.stringify(texto.slice(0, 120))}`);
    await page.screenshot({ path: path.join('qa-artifacts', `offline-${modo}.png`) });
  } catch (e) { nota('offline', `navegar sin red falla: ${String(e).slice(0, 160)}`); }
  await ctx.setOffline(false);

  // 2. Consentimiento: no debe haber banner ni scripts de terceros antes de interactuar
  actual = '/';
  const terceros = [];
  const p2 = await ctx.newPage();
  p2.on('request', (r) => { if (new URL(r.url()).origin !== new URL(BASE).origin) terceros.push(r.url()); });
  await p2.goto(BASE + '/', { waitUntil: 'networkidle' });
  const banner = await p2.locator('[id*=cookie i], [class*=cookie i], [id*=consent i], [class*=consent i]').count();
  console.log(`Banner cookies: ${banner}; terceros en local: ${modo === 'local' ? terceros.length : 'n/a'}`);
  if (modo === 'local' && terceros.length) nota('consentimiento', `peticiones a terceros en carga local: ${terceros.slice(0, 3).join(', ')}`);
  await p2.close();

  // 3. Formularios de todas las paginas
  const paginas = modo === 'local' ? paginasLocales() : ['/', '/cuaderno/', '/herramientas/', '/lectores-beta/', '/comunidad/', '/libros/'];
  const resumenForms = [];
  for (const p of paginas) {
    actual = p;
    try { await page.goto(BASE + p, { waitUntil: 'load', timeout: 20000 }); } catch (e) { nota('carga', `${p}: ${String(e).slice(0, 100)}`); continue; }
    await page.waitForTimeout(300);
    const info = await page.evaluate(() => {
      const out = [];
      const nombre = (el) => (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)) || el.closest('label') || el.getAttribute('title') || el.getAttribute('placeholder')) ? true : false;
      for (const el of document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]), select, textarea')) {
        if (el.tabIndex === -1 && el.name === 'website') continue;
        if (!nombre(el)) out.push(`campo sin nombre accesible: ${el.outerHTML.slice(0, 100)}`);
        if (el.type === 'email' && !el.autocomplete) out.push(`email sin autocomplete: ${el.id || el.name}`);
      }
      for (const f of document.querySelectorAll('form')) {
        const m = (f.getAttribute('method') || 'get').toLowerCase();
        if (m === 'get' && f.querySelector('input[type=email]')) out.push('formulario de email por GET');
        for (const b of f.querySelectorAll('button:not([type])')) out.push(`boton sin type: ${b.textContent.trim().slice(0, 30)}`);
      }
      return { n: document.forms.length, out };
    }).catch((e) => { nota('carga', `${p}: navega sola al cargar (${String(e).slice(0, 60)})`); return { n: 0, out: [] }; });
    resumenForms.push({ p, n: info.n });
    for (const m of info.out) nota('formulario', `${p}: ${m}`);
  }

  // 4. Newsletter: invalido por teclado, valido con doble Enter -> una sola peticion
  for (const p of ['/', '/cuaderno/']) {
    actual = `newsletter ${p}`;
    await page.goto(BASE + p, { waitUntil: 'load' });
    const form = page.locator('form[data-newsletter-source]:visible').first();
    if (!(await form.count())) { console.log(`sin formulario newsletter en ${p}`); continue; }
    await form.scrollIntoViewIfNeeded({ timeout: 5000 });
    const email = form.locator('input[type=email]').first();
    await email.fill('correo-invalido');
    await email.press('Enter');
    await page.waitForTimeout(400);
    const estado = await form.evaluate((f) => (f.querySelector('[role=status],[aria-live],.newsletter__status,[id*=status]')?.textContent || '').trim());
    if (!/v[aá]lido|correo|email/i.test(estado)) nota('newsletter', `${p}: email invalido por Enter sin mensaje en espanol (estado=${JSON.stringify(estado)})`);
    let envios = 0;
    const esSubscribe = (u) => u.hostname.includes('subscribe');
    await page.route(esSubscribe, async (route) => {
      if (route.request().method() === 'POST') { envios += 1; await new Promise((r) => setTimeout(r, 600)); await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: '{"ok":true,"state":"pending_confirmation"}' }); } else await route.continue();
    });
    await email.fill('lector.prueba@example.com');
    const gdpr = form.locator('input[type=checkbox]');
    if (await gdpr.count()) await gdpr.first().check();
    await email.press('Enter');
    await email.press('Enter').catch(() => {});
    await form.locator('button[type=submit], button:not([type])').first().click({ timeout: 1500 }).catch(() => {});
    await page.waitForTimeout(1500);
    if (envios > 1) nota('newsletter', `${p}: doble envio (${envios} POST con Enter+Enter+clic)`);
    await page.unroute(esSubscribe);
  }

  // 5. Fichas (solo publicada: en local las fichas se generan en el despliegue)
  if (modo === 'publicada') {
    const fichas = await fichasPublicadas(60);
    let i = 0;
    for (const p of fichas) {
      actual = p; i += 1;
      try { await page.goto(BASE + p, { waitUntil: 'load', timeout: 25000 }); } catch (e) { nota('ficha', `${p}: ${String(e).slice(0, 100)}`); continue; }
      const sobre = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (sobre > 1) nota('ficha', `${p}: desbordamiento horizontal ${sobre}px`);
    }
    console.log(`fichas recorridas: ${i}`);
  }

  fs.writeFileSync(informe, JSON.stringify({ modo, fallos, resumenForms }, null, 2));
  console.log(`\n${fallos.length} fallos. Informe: ${informe}`);
} finally {
  await browser.close();
}
