// Panel de filtros del catálogo para los QA de navegador (#2134).
// - Las secciones son <details> y casi todas llegan plegadas: un control dentro de una cerrada no es visible.
// - En móvil (≤900 px) el panel es un diálogo modal que deja el resto de la página inerte (buscador incluido):
//   se abre con «Filtrar» y se cierra con «Ver resultados» (data-catalogue-apply).
// - El buscador (data-filter="q") vive fuera del formulario de filtros: no lleva el prefijo [data-catalogue-filters].

// Abre el panel como lo haría el lector: en móvil pulsa «Filtrar»; en escritorio no hace falta.
export async function openFilters(page) {
  const toggle = page.locator('[data-catalogue-refine-toggle]');
  if (await toggle.isVisible() && await toggle.getAttribute('aria-expanded') === 'false') await toggle.click();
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

// Deja visible el control que casa con el selector: abre el panel y los <details> que lo envuelven.
export async function revealFilter(page, selector) {
  await openFilters(page);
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
