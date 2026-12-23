// Reglas del listado del catálogo para los QA: las MISMAS que usa la web, leídas de assets/reading-catalogue.js entre
// las marcas `// <reglas-catalogo>` y `// </reglas-catalogo>` (vista por defecto publicados/próximos/novedades/todos,
// portada provisional, rutas de Amazon tipo > gen > sub y grande, orden por precio). Hasta el 23/12 cada QA llevaba su
// copia y se quedaron atrás con «Incluir próximamente» (#2577) y las rutas (#2686, #2728): la QA estuvo roja 3 días.
// No copies una regla en un QA: impórtala de aquí. tests/test_reglas_catalogo_unica.py vigila que no vuelvan las copias.
import fs from 'node:fs';

const ENGINE = new URL('../../assets/reading-catalogue.js', import.meta.url);
const MARKS = /\/\/ <reglas-catalogo>[\s\S]*?\/\/ <\/reglas-catalogo>/;

export function fuenteReglas() {
  const block = fs.readFileSync(ENGINE, 'utf8').match(MARKS)?.[0];
  if (!block) throw new Error('assets/reading-catalogue.js sin el bloque <reglas-catalogo>: los QA no tienen oráculo');
  return block;
}

// Sonar javascript:S1523 revisado (23/12): el código sale de assets/reading-catalogue.js del propio repo, no de una
// entrada externa; es la forma de ejecutar en Node el mismo bloque que usa el navegador sin copiarlo.
export const reglas = new Function(`${fuenteReglas()}\nreturn catalogueRules;`)(); // NOSONAR

// Día de Madrid de la página (el mismo que usa el motor).
export const hoyMadrid = page => page.evaluate(() => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()));

// Rutas de Amazon de la página (el JSON que lee el motor) ya resueltas a nombres: tabla[i] = {tipo, gen, sub, grande}.
export const tablaDeRutas = async page => reglas.routeTable(await page.evaluate(() => {
  try { return JSON.parse(document.querySelector('script[data-catalogue-routes]')?.textContent || 'null'); } catch { return null; }
}));

// Facetas de la página (las casillas que hay de verdad, también las de rutas creadas por el motor).
export const facetasDeLaPagina = page => page.evaluate(() => [...new Set([...document.querySelectorAll('input[data-facet]')].map(b => b.dataset.facet))]);

// ¿Casa la ficha `d` (dataset) con las casillas marcadas `v` ({faceta: [valores]})? Misma semántica que facetMatch del
// motor con el mercado vacío (como lo sirven los QA): rutas juntas (una ruta debe cumplir todo), grupo con varios
// valores, formato los de la ficha y el resto, categorías.
export function casaFacetas(d, v, tabla, facetas) {
  const routeKeys = reglas.ROUTE_KEYS.filter(k => facetas.includes(k));
  if (!reglas.routesMatch(reglas.routesOf(d, tabla), v, routeKeys)) return false;
  return facetas.filter(k => !routeKeys.includes(k)).every(k => {
    const chosen = reglas.pick(v[k]);
    if (!chosen.length) return true;
    if (k === 'grupo') return chosen.some(x => reglas.groups(d).includes(x));
    if (k === 'formato') { const f = (d.formats || '').split(' '); return chosen.some(x => f.includes(x)); }
    return chosen.some(x => reglas.categories(d).includes(x));
  });
}

// ¿Sale en el listado con esta consulta (sin texto ni mercado)? Vista + portada + facetas + extensión + orden por precio.
export function enListado(d, consulta, {day, tabla, facetas}) {
  const v = consulta;
  const pages = Number(d.pages), range = !pages ? '' : pages < 200 ? 'breve' : pages < 400 ? 'media' : pages < 600 ? 'larga' : 'muy-larga';
  return reglas.coverOk(d, v) && reglas.inView(d, v, day) && (!v.paginas || v.paginas === range) && reglas.pricedForSort(d, v) && casaFacetas(d, v, tabla, facetas);
}
