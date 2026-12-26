// Medición del catálogo en móvil (390x844): primer filtro, paginación y filtros, con y sin índice JSON.
// Uso: node scripts/medir-catalogo-movil.mjs [urlBase] [--sin-indice]
// El «antes» se simula bloqueando recomendaciones/indice-catalogo.json (el JS cae a la ruta de páginas).
import { chromium } from 'playwright';

const base = (process.argv[2] && !process.argv[2].startsWith('--') ? process.argv[2] : 'https://davidportodiaz.com').replace(/\/$/, '');
const sinIndice = process.argv.includes('--sin-indice');
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36';

const browser = await chromium.launch({ headless: true });
const resultado = { variante: sinIndice ? 'sin-indice' : 'con-indice', base };
try {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, userAgent: UA, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const errores = [];
  page.on('pageerror', (e) => errores.push(String(e).slice(0, 160)));
  if (sinIndice) await page.route(/\/recomendaciones\/indice-catalogo(?:-vista|-resto)?\.json/, (r) => r.abort());
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  let bytes = 0, peticiones = 0, paginasHtml = 0;
  cdp.on('Network.loadingFinished', (e) => { bytes += e.encodedDataLength; });
  page.on('request', (r) => { peticiones++; if (/\/recomendaciones\/(pagina\/\d+\/)?(index\.html)?$/.test(new URL(r.url()).pathname) && new URL(r.url()).pathname.includes('/pagina/')) paginasHtml++; });
  const marca = () => ({ bytes, peticiones, paginasHtml });
  const delta = (a, b) => ({ kb: Math.round((b.bytes - a.bytes) / 1024), peticiones: b.peticiones - a.peticiones, paginas: b.paginasHtml - a.paginasHtml });
  const cuenta = async () => (await page.textContent('[data-catalogue-count]')).trim();

  const restaurar = async () => { await page.waitForFunction((ini) => document.querySelector('[data-catalogue-count]').textContent.trim() === ini, base0.v, { timeout: 20000 }).catch(async () => { resultado.restaurar_fallo = (resultado.restaurar_fallo || []).concat(await cuenta()); }); };
  let t0 = Date.now();
  await page.goto(base + '/recomendaciones/', { waitUntil: 'load' });
  resultado.carga_ms = Date.now() - t0;
  await page.waitForFunction(() => !document.querySelector('#catalogue-search-form fieldset[disabled]'), null, { timeout: 60000 });
  resultado.filtros_listos_ms = Date.now() - t0;
  const m0 = marca();
  resultado.carga_total = { kb: Math.round(m0.bytes / 1024), peticiones: m0.peticiones };

  const inicial = await cuenta();
  const base0 = { v: inicial };
  resultado.total_inicial = inicial;

  // 1) Primer filtro: buscar «quijote» (1 clic en el campo + escribir)
  let a = marca(); t0 = Date.now();
  await page.fill('[data-filter="q"]', 'quijote');
  await page.waitForFunction((ini) => (t => /^[\d.]+ libros?$/.test(t) && t !== ini)(document.querySelector('[data-catalogue-count]').textContent.trim()), inicial, { timeout: 60000 });
  resultado.buscar_quijote = { ms: Date.now() - t0, resultado: await cuenta(), ...delta(a, marca()), clics: 1 };
  await page.fill('[data-filter="q"]', '');
  await page.waitForFunction(() => /^[\d.]+ libros?$/.test(document.querySelector('[data-catalogue-count]').textContent.trim()) && !/^19 /.test(document.querySelector('[data-catalogue-count]').textContent.trim()), null, { timeout: 30000 }); await page.waitForTimeout(500); base0.v = await cuenta(); resultado.total_filtrable = base0.v;

  // 2) Género (abrir Filtros + marcar): 2 clics
  async function marcarFacet(grupo, valor) {
    const abierto = await page.getAttribute('[data-catalogue-refine-toggle]', 'aria-expanded');
    if (abierto !== 'true') await page.click('[data-catalogue-refine-toggle]');
    const sel = `input[data-facet="${grupo}"][value="${valor}"]`;
    await page.locator(sel).evaluate((el) => { el.closest('details')?.setAttribute('open', ''); });
    const antes = await cuenta();
    const t = Date.now();
    await page.locator(sel).check({ force: true });
    await page.waitForFunction((ini) => (t => /^[\d.]+ libros?$/.test(t) && t !== ini)(document.querySelector('[data-catalogue-count]').textContent.trim()), antes, { timeout: 60000 });
    const ms = Date.now() - t;
    const r = await cuenta();
    await page.locator(sel).uncheck({ force: true });
    await restaurar();
    return { ms, resultado: r };
  }
  const generoSel = await page.locator('input[data-facet="genero"]').evaluateAll((els) => els.map((e) => e.value));
  const genero = generoSel.includes('historia') ? 'historia' : generoSel[0];
  a = marca(); resultado.genero = { valor: genero, ...(await marcarFacet('genero', genero)), ...delta(a, marca()), clics: 2 };
  a = marca(); resultado.formato = { valor: 'ebook', ...(await marcarFacet('formato', (await page.locator('input[data-facet="formato"]').evaluateAll((els) => els.map((e) => e.value))).find((v) => /ebook|kindle/.test(v)) || 'ebook')), ...delta(a, marca()), clics: 1 };

  // 3) Fecha: publicado desde 2024-01-01
  a = marca(); let ant = await cuenta(); let t = Date.now();
  await page.locator('[data-filter="desde"]').evaluate((el) => { el.closest('details')?.setAttribute('open', ''); });
  await page.fill('[data-filter="desde"]', '2024-01-01');
  await page.locator('[data-filter="desde"]').dispatchEvent('change');
  await page.waitForFunction((ini) => (t => /^[\d.]+ libros?$/.test(t) && t !== ini)(document.querySelector('[data-catalogue-count]').textContent.trim()), ant, { timeout: 60000 });
  resultado.fecha_desde_2024 = { ms: Date.now() - t, resultado: await cuenta(), ...delta(a, marca()) };
  await page.fill('[data-filter="desde"]', ''); await page.locator('[data-filter="desde"]').dispatchEvent('change');
  await restaurar();

  // 4) Orden: más antiguos
  a = marca(); t = Date.now();
  const primera = await page.locator('.catalogue-card, [data-catalogue-card]').first().innerText().catch(() => '');
  await page.selectOption('[data-filter="orden"]', 'fecha_asc');
  await page.waitForFunction((p) => { const c = document.querySelector('.catalogue-card, [data-catalogue-card]'); return c && c.innerText !== p; }, primera, { timeout: 60000 });
  resultado.orden_mas_antiguos = { ms: Date.now() - t, ...delta(a, marca()) };
  await page.selectOption('[data-filter="orden"]', 'editorial');
  await page.waitForTimeout(800);

  // 5) Paginación: siguiente
  a = marca(); t = Date.now();
  const antes = await page.locator('.catalogue-card, [data-catalogue-card]').first().innerText().catch(() => '');
  await page.locator('a[rel="next"][data-catalogue-page]').first().evaluate((el) => el.click());
  await page.waitForFunction((p) => { const c = document.querySelector('.catalogue-card, [data-catalogue-card]'); return c && c.innerText !== p; }, antes, { timeout: 60000 });
  resultado.pagina_siguiente = { ms: Date.now() - t, ...delta(a, marca()) };

  const final = marca();
  resultado.total_sesion = { kb: Math.round(final.bytes / 1024), peticiones: final.peticiones, paginas_html: final.paginasHtml };
  resultado.errores_js = errores;
} catch (e) {
  resultado.fallo = String(e).slice(0, 300);
} finally {
  await browser.close();
}
console.log(JSON.stringify(resultado, null, 1));
process.exit(resultado.fallo ? 1 : 0);
