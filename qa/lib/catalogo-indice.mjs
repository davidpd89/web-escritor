// Oráculo de las pruebas del catálogo sin depender del DOM (#2383): solo la página visible tiene tarjetas
// `[data-catalogue-book]`; el catálogo completo está en `indice-catalogo.json` (cols = atributos data-* en kebab,
// '' = atributo ausente, '1' = atributo booleano). Se devuelven «pseudotarjetas» `{dataset}` con las mismas claves
// camelCase que `HTMLElement.dataset`, omitiendo los ausentes para que `dataset.x === undefined` siga valiendo.

// Se ejecuta dentro del navegador (page.evaluate); también sirve como cuerpo de un evaluate más grande.
export async function leerIndiceEnNavegador() {
  const root = document.querySelector('[data-reading-catalogue]');
  const url = new URL(root?.dataset.catalogueIndex || '/recomendaciones/indice-catalogo.json', location.href);
  const response = await fetch(url);
  if (!response.ok) throw new Error(`índice del catálogo: HTTP ${response.status}`);
  const data = await response.json();
  const keys = data.cols.map(col => col.replace(/-([a-z])/g, (_, ch) => ch.toUpperCase()));
  return data.rows.map(row => {
    const dataset = {};
    keys.forEach((key, i) => { if (row[i] !== '') dataset[key] = String(row[i]); });
    return {dataset};
  });
}

export const fichasDelIndice = page => page.evaluate(leerIndiceEnNavegador);
