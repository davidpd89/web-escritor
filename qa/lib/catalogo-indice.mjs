// Oráculo de las pruebas del catálogo sin depender del DOM (#2383): solo la página visible tiene tarjetas
// `[data-catalogue-book]`; el catálogo completo está en `indice-catalogo.json` (cols = atributos data-* en kebab,
// '' = atributo ausente, '1' = atributo booleano). Se devuelven «pseudotarjetas» `{dataset}` con las mismas claves
// camelCase que `HTMLElement.dataset`, omitiendo los ausentes para que `dataset.x === undefined` siga valiendo.
//
// El índice puede venir en formato 1 (`rows`) o 2 (23/12, por columnas con diccionario: `encode_catalogue_index` en
// scripts/build-reading-catalogue.py, `decodeIndex` en assets/reading-catalogue.js). Las pruebas leen siempre las filas
// de texto con `filasDelIndice`; nunca `data.rows` a pelo, que en el formato 2 no existe.

// Autocontenida (sin cierres ni imports) para poder inyectarla en el navegador con `String(filasDelIndice)`.
export function filasDelIndice(data) {
  if (data?.schema_version === 1 && Array.isArray(data.cols) && Array.isArray(data.rows)) return {cols: data.cols, rows: data.rows};
  if (data?.schema_version !== 2 || !Array.isArray(data.cols) || !Number.isSafeInteger(data.total)) throw new Error(`índice del catálogo: formato desconocido (schema_version ${data?.schema_version})`);
  const {cols, total} = data, dict = data.dict || {}, columns = data.columns || {};
  for (const col of cols) if (!Array.isArray(columns[col]) || columns[col].length !== total) throw new Error(`índice del catálogo: columna ${col} incompleta`);
  const isbn = cols.indexOf('isbn'), id = cols.indexOf('book-id');
  const rows = [];
  for (let i = 0; i < total; i++) {
    const row = cols.map(col => Array.isArray(dict[col]) ? dict[col][columns[col][i]] ?? '' : columns[col][i]);
    if (id >= 0 && row[id] === 0 && isbn >= 0) row[id] = 'isbn-' + row[isbn];
    rows.push(row);
  }
  return {cols, rows};
}

// Se ejecuta dentro del navegador (page.evaluate): el JSON tal cual lo sirve la web.
export async function leerIndiceEnNavegador() {
  const root = document.querySelector('[data-reading-catalogue]');
  const url = new URL(root?.dataset.catalogueIndex || '/recomendaciones/indice-catalogo.json', location.href);
  const lee = async u => { const response = await fetch(u); if (!response.ok) throw new Error(`índice del catálogo: HTTP ${response.status}`); return response.json(); };
  const base = await lee(url);
  if (base.schema_version !== 2 || base.cols.includes('title')) return base;
  // Título, autor y editorial van aparte (24/12): las pruebas leen el índice entero, con las filas en el mismo orden.
  const textos = await lee(new URL('/recomendaciones/indice-textos.json' + url.search, location.href));
  if (textos.version !== base.version || textos.total !== base.total) throw new Error('índice del catálogo: los textos son de otra versión');
  return {...base, cols: [...base.cols, ...textos.cols], dict: {...base.dict, ...textos.dict}, columns: {...base.columns, ...textos.columns}};
}

// Filas como objetos {col-kebab: texto}, con todas las columnas.
export const librosDelIndice = async page => {
  const {cols, rows} = filasDelIndice(await page.evaluate(leerIndiceEnNavegador));
  return rows.map(row => Object.fromEntries(cols.map((col, i) => [col, row[i]])));
};

export const fichasDelIndice = async page => {
  const {cols, rows} = filasDelIndice(await page.evaluate(leerIndiceEnNavegador));
  const keys = cols.map(col => col.replace(/-([a-z])/g, (_, ch) => ch.toUpperCase()));
  return rows.map(row => {
    const dataset = {};
    keys.forEach((key, i) => { if (row[i] !== '') dataset[key] = String(row[i]); });
    return {dataset};
  });
};
