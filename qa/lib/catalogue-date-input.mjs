import assert from 'node:assert/strict';

export async function checkCatalogueDateInput(page) {
  // La fecha de publicación va en una sección plegable del panel lateral.
  await page.locator('[data-panel-section="fechas"]').evaluateAll(sections => sections.forEach(d => { d.open = true; }));
  // Día = mes para funcionar con el orden nativo dd/mm y mm/dd. Teclear, no fill():
  // Chromium emite change por cada cifra del año y antes se reescribía el campo (#2068).
  for (const [key, typed, iso] of [['desde', '01012020', '2020-01-01'], ['hasta', '12122026', '2026-12-12']]) {
    const field = page.locator(`[data-filter="${key}"]`);
    await field.click();
    await field.press('Home');
    await page.keyboard.type(typed, {delay: 40});
    assert.equal(await field.inputValue(), iso, `${key}: fecha tecleada cifra a cifra`);
    await field.blur();
    assert.equal(new URL(page.url()).hash.includes(`${key}=${iso}`), true, `${key}: fecha aplicada`);
  }
  const from = page.locator('[data-filter="desde"]'), to = page.locator('[data-filter="hasta"]');
  await to.focus();
  await to.fill('2019-12-12');
  assert.equal(await to.inputValue(), '2019-12-12', 'no corregir el rango durante la edición');
  await to.blur();
  assert.equal(await to.inputValue(), await from.inputValue(), 'hasta ≥ desde al salir del campo');
  for (const field of [from, to]) { await field.focus(); await field.fill(''); await field.blur(); }
}
