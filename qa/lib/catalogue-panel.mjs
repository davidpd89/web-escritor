// Panel de filtros del catálogo para los QA de navegador (#2134).
// - Las secciones son <details> y casi todas llegan plegadas: un control dentro de una cerrada no es visible.
// - En móvil (≤900 px) el panel es un diálogo modal que deja el resto de la página inerte (buscador incluido):
//   se abre con «Filtrar» y se cierra con «Ver resultados» (data-catalogue-apply).
// - El buscador (data-filter="q") vive fuera del formulario de filtros: no lleva el prefijo [data-catalogue-filters].

// Abre el panel como lo haría el lector: en móvil pulsa «Filtrar»; en escritorio no hace falta.
import { pulsarFlotante } from './flotantes.mjs';
export async function openFilters(page) {
  const toggle = page.locator('[data-catalogue-refine-toggle]');
  if (await toggle.isVisible() && await toggle.getAttribute('aria-expanded') === 'false') await pulsarFlotante(toggle);
}

// Cierra el diálogo móvil con «Ver resultados» (en escritorio ese botón no se ve y no se toca).
export async function closeFilters(page) {
  const apply = page.locator('[data-catalogue-apply]:visible');
  if (await apply.count()) await apply.first().click();
}

// Abre el panel (si es móvil) y todas las secciones plegables; devuelve cuántas abrió.
export async function openFilterSections(page) {
  await openFilters(page);
  return page.evaluate(() => {
    let opened = 0;
    for (const d of document.querySelectorAll('.catalogue-sidebar details, [data-catalogue-refine] details')) if (!d.open) { d.open = true; opened++; }
    return opened;
  });
}

// Grupos de casillas «fuera de escena» (#2767): con las categorías de Amazon la construcción oculta el «Tipo de libro»
// y el «Género» antiguos (data-facet-offstage hidden; PANEL_REQUIRED en scripts/build-reading-catalogue.py). Siguen
// filtrando por URL, pero no tienen caja: un clic o un scrollIntoViewIfNeeded sobre ellos agota el tiempo de Playwright.
// Los recorridos con ratón eligen el grupo que ve el lector con visibleFacet(); revealFilter rechaza los de fuera de escena.
export const GENRE_FACETS = ['gen', 'genero'];
export const TYPE_FACETS = ['tipo', 'grupo'];

// Primera clave de `candidates` cuyo grupo se ve en el panel (ni hidden ni fuera de escena); null si ninguna.
export async function visibleFacet(page, candidates = GENRE_FACETS) {
  for (const k of candidates) {
    const group = page.locator(`details[data-facet-group="${k}"]`);
    if (!await group.count()) continue;
    if (await group.first().evaluate(d => !d.hidden && !d.hasAttribute('data-facet-offstage'))) return k;
  }
  return null;
}

// Valores de una faceta en cada tarjeta visible: las de Amazon (tipo, gen, sub, grande) salen de data-rutas y del JSON
// de rutas de la página, como en reading-catalogue.js; el resto, de data-categories.
export function cardFacetValues(page, facet) {
  return page.locator('[data-catalogue-book]:visible').evaluateAll((cards, k) => {
    let table = null;
    try {
      const d = JSON.parse(document.querySelector('script[data-catalogue-routes]')?.textContent || 'null');
      const i = ['tipo', 'gen', 'sub', 'grande'].indexOf(k);
      if (d && i >= 0) table = d.routes.map(r => (String(r).split('|')[i] || '').split(',').filter(Boolean).map(n => d.names[k]?.[Number(n)]?.[0]));
    } catch { table = null; }
    return cards.map(c => table
      ? (c.dataset.rutas || '').split(' ').filter(Boolean).flatMap(i => table[Number(i)] || [])
      : (c.dataset.categories || '').split(' ').filter(Boolean));
  }, facet);
}

// Deja visible el control que casa con el selector: abre el panel y los <details> que lo envuelven.
export async function revealFilter(page, selector) {
  await openFilters(page);
  const offstage = await page.locator(selector).first().evaluate(el => el.closest('[data-facet-offstage]')?.dataset.facetGroup || '');
  if (offstage) throw new Error(`«${selector}» está en el grupo «${offstage}», fuera de escena: elige el grupo visible con visibleFacet()`);
  await page.locator(selector).first().evaluate(el => { for (let d = el.closest('details'); d; d = d.parentElement?.closest('details')) d.open = true; });
}

// Marca o desmarca una casilla de faceta aunque su sección esté plegada o la opción quede tras «Ver todas (N)».
export async function setFacet(page, facet, value, checked = true) {
  const box = page.locator(`input[data-facet="${facet}"][value="${value}"]`);
  await revealFilter(page, `input[data-facet="${facet}"][value="${value}"]`);
  if (!await box.isVisible()) {
    const more = box.locator('xpath=ancestor::details[1]').locator('[data-facet-more]');
    if (await more.isVisible()) await more.click();
  }
  await box.setChecked(checked);
}

// Escribe en el buscador: en móvil cierra antes el diálogo, que lo deja inerte.
export async function fillSearch(page, text) {
  await closeFilters(page);
  await page.locator('[data-filter="q"]').fill(text);
}

// Elige el orden como el lector: en escritorio el select de la cabecera de resultados; en móvil (≤900 px) ese select
// se oculta y «Ordenar» abre una hoja con su copia.
export async function setOrden(page, value) {
  const select = page.locator('[data-filter="orden"]');
  if (await select.isVisible()) { await select.selectOption(value); return; }
  await page.locator('[data-catalogue-mobile-sort]').click();
  await page.locator('.catalogue-sort-sheet select').selectOption(value);
}

// Lo que deja en la dirección marcar una casilla de filtro sobre un estado. «Sagas» pasa la vista a publicados y próximos
// (#3575: su número cuenta también los tomos por salir), así que su enlace lleva estado=todos.
export function hashDeOpcion({ facet, value }, state = '') {
  const partes = [state, `${facet}=${encodeURIComponent(value)}`];
  if (facet === 'saga' && !new URLSearchParams(state).has('estado')) partes.push('estado=todos');
  return partes.filter(Boolean).join('&');
}
