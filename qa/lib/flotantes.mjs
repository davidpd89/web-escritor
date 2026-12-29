// En móvil, al bajar por la página los botones flotantes (Ordenar/Filtrar, guía, asistente…) se retiran a propósito
// (#3415: `data-bajando`, lo pone v1-shell.js) y vuelven en cuanto se sube un poco. Quien quiere pulsarlos sube; la QA también.
export async function mostrarFlotantes(page) {
  if (!(await page.evaluate(() => document.documentElement.hasAttribute('data-bajando')))) return;
  await page.evaluate(() => window.scrollBy({ top: -40, behavior: 'instant' }));
  await page.waitForFunction(() => !document.documentElement.hasAttribute('data-bajando'), null, { timeout: 5000 });
}

// Pulsar un botón flotante («Filtrar») como quien usa el móvil. Pulsarlo a pelo falla o da en lo que hay debajo si la
// página venía bajando: tests/test_qa_flotantes.py impide que una QA lo haga.
export async function pulsarFlotante(boton, { gesto = 'click', ...opciones } = {}) {
  await mostrarFlotantes(boton.page());
  await boton[gesto](opciones);
}
