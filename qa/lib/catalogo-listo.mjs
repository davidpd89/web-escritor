// Espera común del catálogo (24/12): leer la vista solo cuando el motor ha terminado.
// Carreras medidas en recommendations-browser-qa: un goto a otro hash de la misma ruta es navegación en el mismo
// documento y el hashchange (restore) llega después de que goto resuelve (#2868, run 51505846741); y tras un clic las
// facetas y la cascada se repintan un fotograma después (data-facets-pending) o las fichas se rellenan después
// (data-catalogue-painting): user-profiles leía el recuento a los 500 ms y veía la vista de antes (run 51497758538,
// «contemporanea-y-literaria: la casilla anuncia 1483 y salen 24.163»).

// Verdadero en la página cuando el catálogo está cargado y quieto (sin catálogo en la página, también).
export const catalogoQuieto = () => {
  const root = document.querySelector('[data-reading-catalogue]');
  if (!root) return true;
  return root.dataset.catalogueReady === 'true' && !root.dataset.facetsPending && !root.dataset.cataloguePainting
    && !document.querySelector('.catalogue-is-loading');
};

// Dos fotogramas seguidos quieto: un clic programa el repintado en requestAnimationFrame + setTimeout, así que un solo
// sondeo justo después del clic podía ver «quieto» antes de que el motor marcase facetsPending.
export async function catalogoListo(page, { timeout = 60000 } = {}) {
  await page.waitForFunction(catalogoQuieto, null, { timeout, polling: 'raf' });
  await page.evaluate(() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 0))));
  await page.waitForFunction(catalogoQuieto, null, { timeout, polling: 'raf' });
}

// El catálogo no baja su índice ni crea las casillas de Tipo, Género y Subgénero hasta el primer toque (26/12): sin tocar
// nada, catalogoListo esperaba 60 s en balde en cada apertura (~25 min por pasada de user-profiles). Aquí se despierta como
// lo hace un enlace con filtros; no cambia ni la dirección ni lo que se ve.
export async function despertarCatalogo(page, { timeout = 60000 } = {}) {
  await page.waitForFunction(() => {
    const root = document.querySelector('[data-reading-catalogue]');
    if (!root || root.dataset.catalogueReady) return true;
    window.dispatchEvent(new HashChangeEvent('hashchange'));
    return false;
  }, null, { timeout, polling: 250 });
  await catalogoListo(page, { timeout });
}

// Lista a la vista ya cambiada: la anterior se queda atenuada (data-catalogue-painting) hasta que la nueva está lista.
export const listaCambiada = page => page.waitForFunction(() => !document.querySelector('[data-reading-catalogue]')?.dataset.cataloguePainting, null, { timeout: 30000 });

// Casilla aplicada: marcada (o no) y el catálogo quieto. Si nunca llega, no lanza: el assert del QA dirá qué ve.
export async function casillaAplicada(page, facet, value, checked = true, { timeout = 15000 } = {}) {
  await page.waitForFunction(({ facet, value, checked }) => {
    const box = document.querySelector(`input[data-facet="${facet}"][value="${CSS.escape(value)}"]`);
    return box && box.checked === checked;
  }, { facet, value, checked }, { timeout, polling: 100 }).catch(() => {});
  await catalogoListo(page, { timeout }).catch(() => {});
}

// goto que también sirve para cambiar solo el hash de la misma ruta: si es el mismo documento, espera a su hashchange
// (la web puede normalizar el hash, así que no se compara el texto) y después a que el catálogo quede quieto.
export async function irAlCatalogo(page, url, { waitUntil = 'domcontentloaded', timeout = 60000 } = {}) {
  const next = new URL(url, page.url() === 'about:blank' ? 'http://x/' : page.url());
  let mismo = false;
  try { const now = new URL(page.url()); mismo = now.origin === next.origin && now.pathname === next.pathname && now.search === next.search && now.hash !== next.hash; } catch {}
  if (mismo) await page.evaluate(() => { window.__qaHashchange = false; window.addEventListener('hashchange', () => { window.__qaHashchange = true; }, { once: true }); });
  const response = await page.goto(url, { waitUntil, timeout });
  // En un documento nuevo la marca no existe (undefined) y no hay nada que esperar.
  if (mismo) await page.waitForFunction(() => window.__qaHashchange !== false, null, { timeout: 5000 }).catch(() => {});
  await catalogoListo(page, { timeout });
  return response;
}
