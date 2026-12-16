// Paridad del buscador del catálogo: mismas fichas y mismo orden con distintas versiones de assets/reading-catalogue.js.
// Uso: node qa/buscador-paridad-datos.mjs <urlBase> <reading-catalogue.js> <salida.json>
// Los ficheros (script de entrada, salida y comparación) viven en qa-artifacts/: se usa solo el nombre del fichero (Sonar S8707).
// Carga la web indicada con el script local interceptado (mismos datos, solo cambia el JS) y recorre consultas, filtros,
// órdenes y páginas. Se ejecuta con cada versión y se comparan las salidas con `node qa/buscador-paridad-datos.mjs --comparar a.json b.json`.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
const require = createRequire(import.meta.url);
// Las rutas de argv se acotan a qa-artifacts/ (solo el nombre del fichero).
const enArtifacts = (ruta) => {
  const nombre = path.basename(String(ruta || ''));
  if (['', '.', '..'].includes(nombre)) { console.error('nombre de fichero no válido'); process.exit(2); }
  return path.join('qa-artifacts', nombre);
};

if (process.argv[2] === '--comparar') {
  const [a, b] = process.argv.slice(3).map((f) => JSON.parse(fs.readFileSync(enArtifacts(f), 'utf8')));
  let malos = 0;
  for (const caso of Object.keys(a)) {
    if (JSON.stringify(a[caso]) !== JSON.stringify(b[caso])) { malos++; console.log('DIFIERE', caso, '\n  A', JSON.stringify(a[caso]).slice(0, 300), '\n  B', JSON.stringify(b[caso]).slice(0, 300)); }
  }
  console.log(`${Object.keys(a).length} casos, ${malos} diferencias`);
  process.exit(malos ? 1 : 0);
}

const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const base = (process.argv[2] || 'https://davidportodiaz.com').replace(/\/$/, '');
const js = fs.readFileSync(enArtifacts(process.argv[3]), 'utf8');
const salida = enArtifacts(process.argv[4]);
fs.mkdirSync('qa-artifacts', { recursive: true });
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';

const browser = await chromium.launch({ headless: true });
try {
  const ctx = await browser.newContext({ viewport: { width: 1200, height: 900 }, userAgent: UA });
  const page = await ctx.newPage();
  await page.route('**/assets/reading-catalogue.js*', (route) => route.fulfill({ status: 200, contentType: 'application/javascript', body: js }));
  page.on('pageerror', (e) => console.error('pageerror', e.message));
  await page.goto(base + '/recomendaciones/#q=quijote', { waitUntil: 'load', timeout: 120000 });
  await page.waitForSelector('[data-reading-catalogue][data-catalogue-ready="true"]', { timeout: 120000 });
  const facets = await page.evaluate(() => {
    const vals = (k) => [...document.querySelectorAll(`input[data-facet="${k}"]`)].map((b) => b.value);
    return { genero: vals('genero').slice(0, 3), grupo: vals('grupo').slice(0, 2), formato: vals('formato').slice(0, 2), edad: vals('edad').slice(0, 1) };
  });
  const g = facets.genero, gr = facets.grupo, fo = facets.formato;
  const casos = [
    'q=quijote', 'q=QUIJOTE', 'q=quij%C3%B3te', 'q=Cervantes&orden=nombre', 'q=garc%C3%ADa%20m%C3%A1rquez', 'q=cien%20a%C3%B1os', 'q=el&orden=fecha_asc',
    'q=el&orden=fecha_desc&pagina=2', 'q=el&orden=paginas_desc', 'q=el&orden=paginas_asc&pagina=3', 'q=a&orden=precio_ebook', 'q=a&orden=precio_tapa-blanda&pagina=2',
    'orden=ventas', 'orden=valoracion_desc', 'orden=destacados', 'orden=nombre&pagina=4', 'orden=libros_desc', 'q=979-13-8857-417-7', 'q=9791388574177', 'q=ISBN%209791388574177', 'q=%3Cb%3Equijote%3C%2Fb%3E',
    'q=zzzxxqq', 'q=zzzxxqq&genero=' + (g[0] || ''), 'estado=novedades', 'estado=proximos', 'estado=todos&q=a&pagina=3', 'estado=todos&orden=fecha_asc',
    'desde=2024-01-01&hasta=2024-12-31', 'desde=1990-01-01&hasta=1999-12-31&orden=fecha_asc', 'precio_min=5&precio_max=10', 'precio_max=15&precio_formato=ebook', 'paginas=breve', 'paginas=muy-larga&orden=paginas_desc',
    'descuento=10', 'valoracion=4', 'valoracion=menos-3',
    ...g.map((x) => 'genero=' + x), g[0] ? `genero=${g[0]}&precio_max=15&orden=precio_ebook` : '', g.length > 1 ? `genero=${g[0]}&genero=${g[1]}&pagina=2` : '',
    ...gr.map((x) => 'grupo=' + x), gr[0] && fo[0] ? `grupo=${gr[0]}&formato=${fo[0]}` : '', fo[0] ? 'formato=' + fo[0] : '', facets.edad[0] ? 'edad=' + facets.edad[0] : '',
    'q=de%20la&genero=' + (g[0] || '') + '&orden=nombre', 'pagina=9999', '',
  ].filter((x, i, a) => a.indexOf(x) === i);
  const salidaCasos = {};
  for (const caso of casos) {
    await page.evaluate((h) => { location.hash = h; }, caso);
    await page.waitForFunction(() => { const r = document.querySelector('[data-reading-catalogue]'); return !r.dataset.facetsPending && !r.dataset.cataloguePainting; }, null, { timeout: 60000 });
    await page.waitForTimeout(150);
    salidaCasos[caso || '(vacío)'] = await page.evaluate(() => ({
      cuenta: document.querySelector('[data-catalogue-count]').textContent.trim(),
      ids: [...document.querySelectorAll('.catalogue-grid > li:not([hidden])')].map((li) => li.dataset.bookId + (li.querySelector('h3,h2') ? '' : '!')),
      facetas: [...document.querySelectorAll('[data-facet-count]')].map((e) => e.textContent).join(''),
      etiquetas: [...document.querySelectorAll('.catalogue-active__list .catalogue-chip span:first-child')].map((e) => e.textContent).join('|'),
      vacio: !document.querySelector('[data-catalogue-empty]').hidden,
      pagina: document.querySelector('.catalogue-pagination__position')?.textContent || '',
    }));
  }
  fs.writeFileSync(salida, JSON.stringify(salidaCasos, null, 1));
  console.log(`${casos.length} casos -> ${salida}`);
} finally { await browser.close(); }
