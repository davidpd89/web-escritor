// Visual regression baseline (GPT discovery-audit item 25, 2026-09-03): a
// committed set of full-page Chromium screenshots for a representative route
// x breakpoint matrix, diffed against fresh screenshots on every PR.
//
// Chromium only, deliberately: this session already confirmed real,
// unavoidable cross-engine rendering differences (WebKit's Manrope weight
// rendering, Firefox/Chromium text-wrap:balance line counts) that would make
// a cross-engine pixel diff noisy by construction, not a signal of an actual
// regression. Cross-engine behavior is already covered by
// qa/cross-engine-smoke.mjs and friends; this script's job is narrower:
// catch unintended visual drift within one engine.
//
// Baselines must be captured by CI (ubuntu-latest), never locally: local
// Chromium (any OS) renders fonts with different anti-aliasing/hinting than
// the Linux runner that will do every future comparison, which would make
// every route fail on a purely environmental mismatch. Use:
//   node qa/visual-regression-browser.mjs --update-baseline
// only from the "Capture visual baselines" workflow_dispatch job, then
// commit the resulting qa/visual-baselines/*.png from its uploaded artifact.
//
// Usage:
//   node qa/visual-regression-browser.mjs                   # compare mode
//   node qa/visual-regression-browser.mjs --update-baseline  # (re)write baselines
import { chromium } from 'playwright';
import { createServer } from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { PNG } from 'pngjs';
import pixelmatch from 'pixelmatch';
import { trimWhiteTail } from './png-cola-blanca.mjs';
import { publicFile } from './lib/public-path.mjs';

const ROOT = process.cwd();
const BASELINE_DIR = path.join(ROOT, 'qa', 'visual-baselines');
const OUTPUT_DIR = path.join(ROOT, '.ci', 'visual-regression');
const UPDATE_BASELINE = process.argv.includes('--update-baseline');

// Deliberately the same representative set qa/cross-engine-smoke.mjs already
// treats as covering the site's distinct design systems (home, book pages,
// editorial/cuaderno, recommendations, tools, assistant) -- reusing that
// list keeps "representative route" a single decision made once, not two
// diverging opinions about which pages matter.
// Rutas, viewports e ids de baseline: qa/visual-regression-routes.json, el mismo fichero que lee scripts/ci_plan.py
// (CI-032, 06/12/2026). Antes el plan sacaba ROUTES de aquí con una regex que solo veía comillas simples: una ruta
// con comillas dobles se medía en main pero el plan no la veía y daba por cubierta una lista parcial.
const MANIFEST = JSON.parse(fs.readFileSync(new URL('visual-regression-routes.json', import.meta.url), 'utf8'));
const ROUTES = MANIFEST.routes.map((r) => r.route);
const ROUTE_IDS = new Map(MANIFEST.routes.map((r) => [r.route, r.id]));

// PLAN_ROUTES (scripts/ci_plan.py): en una PR que solo toca páginas sueltas, las rutas de ROUTES que toca. Vacío, o
// al escribir baselines, todas. Una ruta que no esté en ROUTES no se mide (no tiene baseline).
function routesToRun() {
  const wanted = (process.env.PLAN_ROUTES || '').split(',').map((r) => r.trim()).filter(Boolean);
  if (UPDATE_BASELINE || wanted.length === 0) return ROUTES;
  const picked = ROUTES.filter((r) => wanted.includes(r));
  console.log(`visual-regression: ${picked.length} de ${ROUTES.length} ruta(s) acotadas por el plan: ${picked.join(', ')}`);
  return picked.length ? picked : ROUTES;
}

const VIEWPORTS = MANIFEST.viewports;

// Per-pixel color-difference sensitivity (pixelmatch's own `threshold`) and
// the share of the page allowed to differ before a route fails. Both are
// deliberately generous: this guards against real visual regressions, not
// against sub-pixel anti-aliasing jitter between two runs of the same engine
// on the same OS.
const PIXEL_THRESHOLD = 0.3;
const MAX_DIFF_RATIO = 0.01;

// Confirmed while building this (12+ back-to-back same-machine local runs,
// PLUS real ubuntu-latest CI runs once #337 actually shipped): most
// route/viewport pairs are perfectly deterministic (0.000% diff against
// their own baseline), but two distinct, unrelated noise sources survive
// every mitigation tried:
//
// 1. Dense, long-form running-text pages (aviso-legal.html, privacidad.html)
//    show a page-wide ~1.5-5.5% speckle between otherwise-identical runs.
//    Ruled out: image decode races (fixed separately, see settle()), GPU
//    rasterization (--disable-gpu made every route flaky, not just these),
//    per-pixel threshold tuning up to 0.3. Reproduced on two unrelated pages,
//    so it's a property of prose volume, not a bug in either page.
//
// 2. --font-ui uses font-display:optional sitewide (deliberate, documented
//    in v1-fonts.css to avoid a real flash-of-fallback CLS regression) --
//    the browser only uses the web font if it's already cached within a
//    ~100ms window of first paint, with no later swap. Each capture starts a
//    fresh, cold context, so that window is a coin flip; a miss shows as a
//    page-wide vertical text shift (every line "doubled" in the diff image).
//    Confirmed by downloading and inspecting the actual diff PNGs from two
//    real CI runs -- recomendaciones and herramientas reproduced this at
//    near-identical percentages build-to-build, i.e. deterministic given the
//    timing, not pure randomness. Tried reloading each page once before
//    capture to pre-warm the font cache -- made it worse (a same-session
//    reload changes some pages' own logic, e.g. the home intro overlay,
//    into a different DOM shape entirely -- dimension mismatches, not
//    diffs). Reverted; not chasing this further tonight.
//
// Both sources still get captured and diffed every run (visible in the
// .ci/visual-regression artifact for manual review) but don't fail the
// check on their own -- soft-gating known engine/timing noise beats hiding
// it or loosening MAX_DIFF_RATIO for every route.
const SOFT_GATED_ROUTES = new Set(MANIFEST.routes.filter((r) => r.soft).map((r) => r.route));

function slugFor(routePath, viewportName) {
  return `${ROUTE_IDS.get(routePath)}__${viewportName}.png`;
}

const MIME = new Map([
  ['.html', 'text/html; charset=utf-8'], ['.css', 'text/css; charset=utf-8'],
  ['.js', 'text/javascript; charset=utf-8'], ['.mjs', 'text/javascript; charset=utf-8'],
  ['.webp', 'image/webp'], ['.png', 'image/png'], ['.jpg', 'image/jpeg'],
  ['.svg', 'image/svg+xml'], ['.woff2', 'font/woff2'], ['.ico', 'image/x-icon'],
  ['.json', 'application/json; charset=utf-8'], ['.mp4', 'video/mp4'],
]);
const server = createServer((req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1');
  const clean = decodeURIComponent(url.pathname.split('?')[0]).replace(/^\/+/, '');
  const file = publicFile(ROOT, '/' + clean);
  if (!fs.existsSync(file) || !fs.statSync(file).isFile()) { res.writeHead(404); res.end(); return; }
  const ext = path.extname(file).toLowerCase();
  res.writeHead(200, { 'Content-Type': MIME.get(ext) || 'application/octet-stream' });
  // font-display:optional/swap deja al azar (ventana de ~100 ms) si la página usa la fuente web o la de reserva,
  // y la página cambia de alto entre capturas (#2075, #2076). Solo en este servidor de pruebas: block espera a la
  // fuente local, que siempre llega, y la captura es determinista. Producción no cambia.
  if (ext === '.css' || ext === '.html') {
    res.end(fs.readFileSync(file, 'utf8').replace(/font-display\s*:\s*(optional|swap|fallback|auto)/g, 'font-display:block'));
  } else {
    res.end(fs.readFileSync(file));
  }
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const ORIGIN = `http://127.0.0.1:${server.address().port}`;

async function blockExternalNetwork(page) {
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
}

// Neutralize the known sources of run-to-run non-determinism identified
// while building this: the intro splash video, the 70%-scroll/exit-intent
// newsletter popup (never scroll-triggered here, but exit-intent needs no
// scroll -- suppress it outright via its own cooldown key), running CSS
// transitions, and blinking text-input carets.
async function stabilize(page) {
  await page.addInitScript(() => {
    try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {}
  });
}

async function settle(page) {
  const introEnter = page.locator('[data-intro-enter]').first();
  if ((await introEnter.count()) > 0 && (await introEnter.isVisible().catch(() => false))) {
    await introEnter.click();
    await page.waitForTimeout(900);
  }
  await page.evaluate(async () => {
    document.querySelectorAll('video').forEach((v) => { try { v.pause(); v.currentTime = 0; } catch {} });
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    // decoding="async" images (deliberate, correct for real users) can be
    // network-loaded but not yet decoded/painted at screenshot time,
    // producing a placeholder-vs-photo coin flip between two otherwise
    // identical runs (confirmed while building this: the home page's Feria
    // del Libro de Madrid photo, ~7% of the page, diffing against itself).
    // Forcing decode() on every image removes that race without touching
    // the site's own loading strategy.
    // Full-page snapshots must request offscreen lazy covers too. decode()
    // alone does not start those requests and deadlocks once the catalogue grows.
    // This affects only the test browser; production keeps loading="lazy".
    for (const img of document.images) img.loading = 'eager';
    await Promise.all(Array.from(document.images, (img) => img.decode().catch(() => {})));
    // 24/12: home móvil salió dos veces seguidas con otra altura (las dos capturas del reintento). La captura
    // completa no empieza hasta que la altura del documento lleva tres lecturas iguales (tope 4 s).
    let last = -1;
    let same = 0;
    for (let i = 0; i < 27 && same < 3; i += 1) {
      await new Promise((resolve) => setTimeout(resolve, 150));
      const h = document.documentElement.scrollHeight;
      same = h === last ? same + 1 : 0;
      last = h;
    }
  });
  await page.waitForTimeout(200);
}

async function capture(browser, routePath, viewport) {
  const context = await browser.newContext({
    viewport: { width: viewport.width, height: viewport.height },
    reducedMotion: 'reduce',
  });
  const page = await context.newPage();
  // Freeze data freshness, not timers: commercial snapshots expire for users,
  // while a screenshot comparison must not change merely with the calendar.
  // Expiry itself is exercised by reading-commerce-browser.mjs.
  await page.clock.setFixedTime(new Date('2026-10-20T16:00:00Z'));
  await blockExternalNetwork(page);
  await stabilize(page);
  // El servidor sirve font-display:block (ver createServer): la fuente web se usa siempre, sin recarga.
  await page.goto(`${ORIGIN}${routePath}`, { waitUntil: 'load', timeout: 20000 });
  await settle(page);
  const buffer = await page.screenshot({ fullPage: true });
  await context.close();
  return buffer;
}

function diffPngs(baselineBuffer, currentBuffer) {
  const baseline = trimWhiteTail(PNG.sync.read(baselineBuffer));
  const current = trimWhiteTail(PNG.sync.read(currentBuffer));
  const width = Math.max(baseline.width, current.width);
  const height = Math.max(baseline.height, current.height);
  if (baseline.width !== current.width || baseline.height !== current.height) {
    return { diffRatio: 1, dimensionMismatch: `${baseline.width}x${baseline.height} -> ${current.width}x${current.height}`, width, height, diffImage: null };
  }
  const diff = new PNG({ width, height });
  const diffPixels = pixelmatch(baseline.data, current.data, diff.data, width, height, { threshold: PIXEL_THRESHOLD });
  return { diffRatio: diffPixels / (width * height), dimensionMismatch: false, width, height, diffImage: PNG.sync.write(diff) };
}

async function main() {
  fs.mkdirSync(BASELINE_DIR, { recursive: true });
  fs.mkdirSync(OUTPUT_DIR, { recursive: true });

  // Chromium headless can flip between subpixel and grayscale text
  // anti-aliasing depending on process/GPU init timing, producing a uniform
  // speckle of ~1% differing pixels across an otherwise-identical page
  // between two runs of the very same code (confirmed while building this:
  // qa/herramientas__mobile.png diffed against itself at exactly 1.019%,
  // twice, with 0% on other pairs) -- a rendering-mode coin flip, not drift.
  // These are Playwright/Chromium's own documented flags for deterministic
  // screenshot testing.
  const browser = await chromium.launch({
    headless: true,
    args: ['--font-render-hinting=none', '--disable-lcd-text', '--force-color-profile=srgb'],
  });
  const results = [];
  try {
    for (const routePath of routesToRun()) {
      for (const viewport of VIEWPORTS) {
        const fileName = slugFor(routePath, viewport.name);
        const baselinePath = path.join(BASELINE_DIR, fileName);
        const currentBuffer = await capture(browser, routePath, viewport);
        fs.writeFileSync(path.join(OUTPUT_DIR, fileName), currentBuffer);

        if (UPDATE_BASELINE) {
          fs.writeFileSync(baselinePath, currentBuffer);
          console.log(`baseline escrito: ${fileName}`);
          continue;
        }

        if (!fs.existsSync(baselinePath)) {
          console.log(`sin-baseline [${fileName}] (primera ejecución: no bloquea)`);
          continue;
        }

        let { diffRatio, dimensionMismatch, diffImage } = diffPngs(fs.readFileSync(baselinePath), currentBuffer);
        if (dimensionMismatch || diffRatio > MAX_DIFF_RATIO) {
          // A full-page shot sometimes lands before the layout settles: one random desktop page per run came out
          // with a different height. A real regression fails both captures; a timing flake passes the second.
          const retryBuffer = await capture(browser, routePath, viewport);
          const retry = diffPngs(fs.readFileSync(baselinePath), retryBuffer);
          if (!retry.dimensionMismatch && retry.diffRatio <= MAX_DIFF_RATIO) {
            console.log(`recaptura [${fileName}] diff=${(diffRatio * 100).toFixed(3)}%${dimensionMismatch ? ' (dimensiones distintas)' : ''} -> ${(retry.diffRatio * 100).toFixed(3)}%`);
            fs.writeFileSync(path.join(OUTPUT_DIR, fileName), retryBuffer);
            ({ diffRatio, dimensionMismatch, diffImage } = retry);
          }
        }
        const softGated = SOFT_GATED_ROUTES.has(routePath);
        const failed = dimensionMismatch || diffRatio > MAX_DIFF_RATIO;
        if (failed && diffImage) {
          fs.writeFileSync(path.join(OUTPUT_DIR, fileName.replace(/\.png$/, '.diff.png')), diffImage);
        }
        const label = failed ? (softGated ? 'soft' : 'FAIL') : 'ok  ';
        console.log(`${label} [${fileName}] diff=${(diffRatio * 100).toFixed(3)}%${dimensionMismatch ? ` (dimensiones distintas ${dimensionMismatch})` : ''}`);
        if (failed && !softGated) results.push({ fileName, diffRatio, dimensionMismatch });
      }
    }
  } finally {
    await browser.close();
    server.close();
  }

  if (UPDATE_BASELINE) {
    console.log(`\nvisual-regression: ${ROUTES.length * VIEWPORTS.length} baseline(s) escritos en ${BASELINE_DIR}`);
    return;
  }

  if (results.length > 0) {
    console.error(`\nvisual-regression: ${results.length} regresión(es) visual(es) por encima del umbral (${(MAX_DIFF_RATIO * 100).toFixed(1)}%)`);
    process.exitCode = 1;
    return;
  }
  console.log('\nvisual-regression: PASS');
}

main().catch((err) => {
  console.error(err);
  server.close();
  process.exitCode = 1;
});
