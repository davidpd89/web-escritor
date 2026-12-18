// Guarda de contaminacion del chrome del sitio para qa/pagefind-search-browser.mjs.
//
// El tope anterior era un numero fijo (<= 8) que no escalaba con el sitio: cada
// ficha de autor /recomendaciones/autores/* que menciona "Kindle" legitimamente
// lo acercaba al tope y rompia main sin que hubiera contaminacion (16/12).
//
// Si el chrome (cabecera/Explorar/pie) volviera al indice, la consulta
// coincidiria con CASI TODAS las paginas no-catalogo indexadas. Por eso el
// umbral es una FRACCION del total de paginas no-catalogo (obtenido con
// pagefind.search(null), que devuelve todo el indice): escala solo al crecer el
// catalogo de autores/listados y sigue fallando si todas las paginas coinciden.
export const CATALOGUE_PREFIX = '/recomendaciones/libros/';
// Contaminacion = coincide al menos esta fraccion de las paginas no-catalogo.
export const CONTAMINATION_RATIO = 0.6;
// Con un indice casi vacio la fraccion no significa nada: exigimos un minimo.
export const MIN_INDEX_PAGES = 10;

export function nonCatalogue(items) {
  return items.filter((item) => !item.url.startsWith(CATALOGUE_PREFIX));
}

export function evaluateChromeContamination(matchedItems, allItems) {
  const total = nonCatalogue(allItems).length;
  const matched = nonCatalogue(matchedItems).length;
  if (total < MIN_INDEX_PAGES) {
    return { ok: false, matched, total, reason: `indice sospechosamente pequeno (${total} paginas no-catalogo < ${MIN_INDEX_PAGES})` };
  }
  const ratio = matched / total;
  return { ok: ratio < CONTAMINATION_RATIO, matched, total, ratio, reason: `${matched}/${total} paginas no-catalogo coinciden (${(ratio * 100).toFixed(0)}%, limite ${CONTAMINATION_RATIO * 100}%)` };
}
