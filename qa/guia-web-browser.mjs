// Guía por zonas (assets/guia-web.js): en cada zona con guía propia, el botón «?» abre Driver.js y cada paso
// apunta a un bloque que existe y se ve en la página real. Si un selector deja de existir, la guía se salta ese
// paso sin avisar; este QA lo detecta comparando los títulos de los pasos con los obligatorios de cada zona.
// Además: Escape a mitad cierra, devuelve el foco al botón y NO deja la zona como vista; «Anterior» vuelve al
// paso previo; al terminar no quedan restos de Driver.js y recargar no vuelve a ofrecer la guía.
// Uso: GUIA_BASE_URL (o RECOMMENDATIONS_BASE_URL) con la web servida; GUIA_PAGINAS=ruta-o-zona,... limita las
// rutas (las fichas se piden por zona: ficha, autor, genero, sello); GUIA_GRABAR=1 imprime los títulos vistos
// (para actualizar OBLIGATORIOS tras cambiar una guía a propósito).
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const base = (process.env.GUIA_BASE_URL || process.env.RECOMMENDATIONS_BASE_URL || 'http://127.0.0.1:4173').replace(/\/+$/, '');
const grabar = process.env.GUIA_GRABAR === '1';

// Títulos que tienen que salir, en orden, por zona y modo (escritorio | móvil). En las zonas «exactas» la lista
// es el recorrido completo; en las de ficha (autor, libro, género, sello) y en la portada depende de los datos o
// del diseño responsive, y solo se exige que los obligatorios salgan en este orden.
const OBLIGATORIOS = {
  // Portada por caminos (#2552): tres puertas y la ayuda; en móvil el menú va plegado. Desde #2719 el orden es
  // Catálogo, David y Soy escritor.
  inicio: {
    exacto: false,
    escritorio: ['Todo empieza aquí', 'Si buscas qué leer', 'Las novelas de David', 'Si escribes', '¿Por dónde empiezo?'],
    movil: ['Si buscas qué leer', 'Las novelas de David', 'Si escribes', '¿Por dónde empiezo?'],
  },
  catalogo: {
    exacto: false,
    // En el orden de la página (01/01). Los paneles «Dentro de…» dependen de menu.json y no son obligatorios.
    escritorio: ['El menú de arriba', 'Resumen de la semana', 'Busca un libro', 'Tipo de libro', 'Los filtros', 'Próximamente y formatos', 'Ordena los resultados'],
  },
  autores: {exacto: true, escritorio: ['Los autores', 'Busca un autor', 'Incluir próximamente', 'Ordena la lista', 'Resultados']},
  autor: {exacto: false, escritorio: ['El autor', 'Todos sus libros']},
  ficha: {exacto: false, escritorio: ['La ficha del libro']},
  // Desde #2242 (editoriales con el diseño de la tarjeta de libro) el buscador de sellos también está a la vista en móvil.
  sellos: {exacto: true, escritorio: ['Las editoriales', 'Encuentra un sello', 'Elige uno']},
  sello: {exacto: false, escritorio: ['Esta editorial', 'Sus libros']},
  atlas: {exacto: true, escritorio: ['El atlas literario', 'Busca una ciudad', 'Las ciudades']},
  // «Los que ya cerraron» solo sale si hay convocatorias cerradas a la vista; en móvil los filtros van plegados.
  convocatorias: {exacto: false, escritorio: ['Concursos literarios', 'Filtra', 'Los concursos'], movil: ['Concursos literarios', 'Los concursos']},
  editoriales: {exacto: true, escritorio: ['Guía de editoriales', 'Filtra', 'Las editoriales']},
  // Los días y los géneros de la semana dependen de lo que salga esa semana.
  'novedades-semana': {exacto: false, escritorio: ['Novedades de la semana', 'Día a día', 'Lo que viene']},
  herramientas: {exacto: true, escritorio: ['Herramientas gratuitas', '¿Qué necesitas hacer?', 'Antes de abrir una']},
  herramienta: {exacto: true, escritorio: ['Para qué sirve', 'Empieza aquí', 'Cómo leer el resultado']},
  obras: {exacto: true, escritorio: ['Obras publicadas', 'Las manecillas del recuerdo', 'Samuel entre mundos', 'Antologías', 'Para lectores y prensa']},
  comunidad: {exacto: true, escritorio: ['La comunidad lectora', 'Telegram', 'Discord', 'Tú eliges los avisos', 'Otras formas de seguir']},
  'lectores-beta': {exacto: true, escritorio: ['Lectores beta', 'Apúntate']},
};
// Ruta → zona. Las fichas se buscan en su índice (el catálogo cambia cada noche; un slug fijo se quedaría viejo).
const ZONAS = {
  '/': 'inicio',
  '/atlas-literario/': 'atlas',
  '/convocatorias-escritores/': 'convocatorias',
  '/comunidad/': 'comunidad',
  '/editoriales/': 'editoriales',
  '/herramientas/': 'herramientas',
  '/herramientas/manuscrito/': 'herramienta',
  '/lectores-beta/': 'lectores-beta',
  '/libros/': 'obras',
  '/recomendaciones/': 'catalogo',
  '/recomendaciones/autores/': 'autores',
  '/recomendaciones/editoriales/': 'sellos',
  '/recomendaciones/novedades-de-la-semana/': 'novedades-semana',
};
const FICHAS = {
  ficha: ['/recomendaciones/', /^\/recomendaciones\/libros\/[^/]+\/$/],
  autor: ['/recomendaciones/autores/', /^\/recomendaciones\/autores\/[^/]+\/$/],
  sello: ['/recomendaciones/editoriales/', /^\/recomendaciones\/editoriales\/[^/]+\/$/],
};
// Pasos de cada zona tal como los declara assets/guia-web.js: [selector, título]. Sirven para decir QUÉ selector
// está muerto (la guía salta el paso sin avisar y con menos de dos pasos ni pone el botón «?»).
const PASOS_GUIA = (() => {
  const js = readFileSync(new URL('../assets/guia-web.js', import.meta.url), 'utf8');
  const zonas = {};
  for (const bloque of js.slice(js.indexOf('const ZONAS = [')).split(/\r?\n    \{\r?\n      id: '/).slice(1)) {
    zonas[bloque.slice(0, bloque.indexOf("'"))] = [...bloque.matchAll(/^\s*\['([^']+)', '([^']+)',/gm)].map(m => ({selector: m[1], titulo: m[2]}));
  }
  return zonas;
})();
// Pasos de la zona cuyo selector no casa con nada en la página abierta (solo los que no dependen de los datos:
// los obligatorios del QA; el resto puede faltar con razón).
const selectoresMuertos = async (page, zona, soloTitulos) => {
  const muertos = [];
  for (const {selector, titulo} of PASOS_GUIA[zona] || []) {
    if (soloTitulos && !soloTitulos.includes(titulo)) continue;
    if (await page.evaluate(s => document.querySelectorAll(s).length, selector) === 0) muertos.push(`«${selector}» (paso «${titulo}»)`);
  }
  return muertos;
};
const filtro = (process.env.GUIA_PAGINAS || '').split(',').map(s => s.trim()).filter(Boolean);
for (const r of filtro) {
  if (!ZONAS[r] && !FICHAS[r]) throw new Error(`GUIA_PAGINAS: «${r}» no es una ruta ni una ficha conocida (${[...Object.keys(ZONAS), ...Object.keys(FICHAS)].join(', ')})`);
}
const browser = await chromium.launch({headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? {executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH} : {})});
const fallos = [];

// GUIA_JS_LOCAL y GUIA_CSS_LOCAL: probar la guía local contra la web publicada (GUIA_BASE_URL) sin desplegar.
const guiaLocal = async (context) => {
  const {GUIA_JS_LOCAL: js, GUIA_CSS_LOCAL: css} = process.env;
  if (js) await context.route(/\/assets\/guia-web\.js/, r => r.fulfill({path: js, contentType: 'application/javascript'}));
  if (css) await context.route(/\/assets\/guia-web\.css/, r => r.fulfill({path: css, contentType: 'text/css'}));
};

const nuevoContexto = async (viewport, extra = {}) => {
  const context = await browser.newContext({viewport, reducedMotion: 'reduce', ...extra});
  await guiaLocal(context);
  // Sin popup de newsletter; el aviso de la guía se aplaza solo en la primera carga (se abre con el botón «?»).
  await context.addInitScript(() => {
    localStorage.setItem('nl-popup-ts', String(Date.now()));
    if (!sessionStorage.getItem('qa-guia-init')) {
      sessionStorage.setItem('qa-guia-init', '1');
      sessionStorage.setItem('dp-guia-web-v1:ahora-no', '*');
    }
  });
  return context;
};

// Primera ficha enlazada desde su índice, para no depender de un slug concreto.
async function resolverFichas(zonas) {
  const context = await nuevoContexto({width: 1280, height: 900});
  const page = await context.newPage();
  const rutas = {};
  try {
    for (const zona of zonas) {
      const [indice, patron] = FICHAS[zona];
      await page.goto(base + indice, {waitUntil: 'domcontentloaded'});
      const hrefs = await page.$$eval('main a[href]', as => as.map(a => new URL(a.href, location.href).pathname));
      const ruta = hrefs.find(h => patron.test(h));
      if (ruta) rutas[ruta] = zona;
      else fallos.push(`no hay ninguna ficha de ${zona} enlazada desde ${indice}`);
    }
  } finally {
    await context.close();
  }
  return rutas;
}

// El elemento resaltado se ve de verdad: visible, opaco y dentro de la pantalla (no basta con tener tamaño).
const pasoActual = () => {
  const el = document.querySelector('.driver-active-element');
  const r = el?.getBoundingClientRect();
  const css = el && getComputedStyle(el);
  const pop = document.querySelector('.driver-popover')?.getBoundingClientRect();
  return {
    titulo: document.querySelector('.driver-popover-title')?.textContent?.trim() || '',
    texto: document.querySelector('.driver-popover-description')?.textContent?.trim() || '',
    visible: Boolean(r && css.visibility === 'visible' && Number(css.opacity) > 0 && r.width > 0 && r.height > 0
      && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth),
    popoverDentro: Boolean(pop && pop.width > 0 && pop.left >= -1 && pop.right <= innerWidth + 1),
  };
};
const esperarPaso = (page, n) => page.waitForFunction(k => document.querySelector('.driver-popover-progress-text')?.textContent?.startsWith(`${k} de`), n);
const estadoZona = (page, zona) => page.evaluate(z => JSON.parse(localStorage.getItem('dp-guia-web-v1') || '{}')[z], zona);
const totalPasos = async page => Number((await page.locator('.driver-popover-progress-text').textContent()).match(/de (\d+)/)?.[1] || 0);

async function probar(ruta, zona, viewport) {
  const movil = viewport.width <= 900;
  const etiqueta = `${viewport.width}px ${ruta}`;
  const context = await nuevoContexto(viewport, movil ? {hasTouch: true, isMobile: true} : {});
  const page = await context.newPage(), errores = [];
  page.on('pageerror', e => errores.push(e.message));
  try {
    const resp = await page.goto(base + ruta, {waitUntil: 'domcontentloaded'});
    assert.ok(resp && resp.ok(), `${etiqueta}: HTTP ${resp && resp.status()}`);
    const boton = page.locator('.dp-guia-boton');
    try {
      await boton.waitFor({state: 'attached', timeout: 20000});
    } catch {
      const muertos = await selectoresMuertos(page, zona);
      throw new Error(`${etiqueta}: la zona ${zona} no pone el botón «?» (con menos de dos pasos visibles la guía no se ofrece); selectores sin elemento en la página: ${muertos.join(', ') || 'ninguno'}`);
    }
    if (await boton.isHidden()) await page.locator('.dp-guia-aviso [data-guia="ahora-no"]').click();
    assert.equal(await boton.getAttribute('aria-label'), 'Guía de esta página', `${etiqueta}: el botón «?» sin nombre accesible`);

    // 1) Abrir con el teclado y cerrar con Escape a mitad: el foco vuelve al botón y la zona NO queda vista.
    await boton.focus();
    await page.keyboard.press('Enter');
    await page.locator('.driver-popover-progress-text').waitFor({timeout: 15000});
    if (await totalPasos(page) > 1) {
      await page.keyboard.press('Escape');
      await page.locator('.driver-popover').waitFor({state: 'detached', timeout: 5000});
      assert.ok(await page.evaluate(() => document.activeElement?.matches('.dp-guia-boton')), `${etiqueta}: tras Escape el foco no vuelve al botón «?»`);
      assert.notEqual(await estadoZona(page, zona), 'visto', `${etiqueta}: cerrar con Escape a mitad deja la zona ${zona} como vista`);
      await boton.click();
      await page.locator('.driver-popover-progress-text').waitFor({timeout: 15000});
    }

    // 2) Recorrido completo, con «Anterior» en el segundo paso.
    const total = await totalPasos(page);
    const titulos = [];
    for (let i = 1; i <= total; i++) {
      await esperarPaso(page, i);
      const paso = await page.evaluate(pasoActual);
      assert.ok(paso.titulo && paso.texto, `${etiqueta}: paso ${i} sin título o texto`);
      assert.ok(paso.visible, `${etiqueta}: paso ${i} («${paso.titulo}») apunta a un bloque que no se ve en pantalla`);
      assert.ok(paso.popoverDentro, `${etiqueta}: paso ${i} («${paso.titulo}»): el globo se sale de la pantalla`);
      titulos.push(paso.titulo);
      if (i === 2) {
        await page.locator('.driver-popover-prev-btn').click();
        await esperarPaso(page, 1);
        assert.equal((await page.evaluate(pasoActual)).titulo, titulos[0], `${etiqueta}: «Anterior» no vuelve al paso 1`);
        await page.locator('.driver-popover-next-btn').click();
        await esperarPaso(page, 2);
      }
      await page.locator(i < total ? '.driver-popover-next-btn' : '.driver-popover-next-btn, .driver-popover-done-btn').first().click();
    }
    await page.waitForFunction(() => !document.querySelector('.driver-popover'), null, {timeout: 5000});
    if (grabar) console.log(`GRABAR ${etiqueta} ${zona}: ${JSON.stringify(titulos)}`);

    const reglas = OBLIGATORIOS[zona];
    assert.ok(reglas, `${etiqueta}: zona ${zona} sin pasos obligatorios en el QA`);
    const esperados = (movil && reglas.movil) || reglas.escritorio;
    const faltan = esperados.filter(t => !titulos.includes(t));
    const causa = async () => {
      const muertos = await selectoresMuertos(page, zona, faltan);
      return muertos.length ? `; selector muerto (no existe en la página): ${muertos.join(', ')}` : '';
    };
    if (reglas.exacto) {
      if (JSON.stringify(titulos) !== JSON.stringify(esperados)) assert.fail(`${etiqueta}: recorrido de ${zona} distinto del esperado: faltan ${JSON.stringify(faltan)}, vistos ${JSON.stringify(titulos)}${await causa()}`);
    } else {
      let j = 0;
      for (const t of titulos) if (t === esperados[j]) j++;
      if (j !== esperados.length) assert.fail(`${etiqueta}: faltan pasos obligatorios de ${zona}: ${JSON.stringify(esperados.slice(j))} (vistos ${JSON.stringify(titulos)})${await causa()}`);
    }

    // 3) Al terminar: vista, sin restos de Driver.js; al recargar (sesión nueva) no se ofrece otra vez.
    assert.equal(await estadoZona(page, zona), 'visto', `${etiqueta}: al terminar no queda la zona ${zona} como vista`);
    const restos = await page.evaluate(() => ({
      overlay: Boolean(document.querySelector('.driver-overlay, .driver-popover')),
      activo: Boolean(document.querySelector('.driver-active-element')),
      bodyClase: [...document.body.classList].filter(c => c.startsWith('driver')).join(' '),
    }));
    assert.deepEqual(restos, {overlay: false, activo: false, bodyClase: ''}, `${etiqueta}: quedan restos de la guía`);
    await page.evaluate(() => sessionStorage.removeItem('dp-guia-web-v1:ahora-no'));
    await page.reload({waitUntil: 'domcontentloaded'});
    await boton.waitFor({state: 'attached', timeout: 20000});
    await page.waitForTimeout(1500);
    assert.equal(await page.locator('.dp-guia-aviso').count(), 0, `${etiqueta}: tras verla entera, al recargar vuelve a ofrecerla`);
    assert.deepEqual(errores, [], `${etiqueta}: errores de página`);
    console.log(`ok ${etiqueta}: ${zona}, ${total} pasos`);
  } catch (e) {
    // Siempre con la página y el ancho, también cuando el error viene de Playwright (p. ej. un timeout).
    const mensaje = e.message.includes(etiqueta) ? e.message : `${etiqueta}: ${String(e.message).split(/\r?\n/)[0]}`;
    fallos.push(mensaje);
    console.error(`FALLO ${mensaje}`);
  } finally {
    await context.close();
  }
}

// Robustez en el catálogo (sus pasos cambian de bloque entre móvil y escritorio): dos clics seguidos abren una
// sola guía; pasar de 1280 a 390 px con la guía abierta la cierra sin restos y sin darla por vista.
async function probarRobustez() {
  const ruta = '/recomendaciones/', zona = 'catalogo', etiqueta = `robustez ${ruta}`;
  const context = await nuevoContexto({width: 1280, height: 900});
  const page = await context.newPage(), errores = [];
  page.on('pageerror', e => errores.push(e.message));
  try {
    await page.goto(base + ruta, {waitUntil: 'domcontentloaded'});
    const boton = page.locator('.dp-guia-boton');
    await boton.waitFor({state: 'attached', timeout: 20000});
    if (await boton.isHidden()) await page.locator('.dp-guia-aviso [data-guia="ahora-no"]').click();
    await page.evaluate(() => { const b = document.querySelector('.dp-guia-boton'); b.click(); b.click(); });
    await page.locator('.driver-popover-progress-text').waitFor({timeout: 15000});
    await page.waitForTimeout(500);
    assert.equal(await page.locator('.driver-popover').count(), 1, `${etiqueta}: doble clic abre más de una guía`);
    await page.setViewportSize({width: 390, height: 844});
    await page.locator('.driver-popover').waitFor({state: 'detached', timeout: 5000});
    assert.equal(await page.locator('.driver-overlay, .driver-active-element').count(), 0, `${etiqueta}: al cruzar el corte quedan restos`);
    assert.notEqual(await estadoZona(page, zona), 'visto', `${etiqueta}: cruzar el corte da la guía por vista`);
    await boton.click();
    await page.locator('.driver-popover-progress-text').waitFor({timeout: 15000});
    assert.ok((await page.evaluate(pasoActual)).visible, `${etiqueta}: tras cruzar el corte, la guía reabierta apunta a un bloque oculto`);
    assert.deepEqual(errores, [], `${etiqueta}: errores de página`);
    console.log(`ok ${etiqueta}`);
  } catch (e) {
    fallos.push(e.message);
    console.error(`FALLO ${e.message}`);
  } finally {
    await context.close();
  }
}

// Carga de Driver.js (revisión GPT r2, 10/12): (a) si falla la descarga, el segundo intento abre la guía sin recargar;
// (b) si la pantalla cruza el corte mientras se descarga, los pasos se toman después y apuntan a bloques visibles;
// (c) cruzar el corte ya en el último paso no da la guía por vista.
async function probarCarga() {
  const ruta = '/recomendaciones/', zona = 'catalogo', etiqueta = `carga ${ruta}`;
  // Sin service worker: lo que sirve él no pasa por page.route y la descarga fallida no se podría simular.
  const context = await nuevoContexto({width: 1280, height: 900}, {serviceWorkers: 'block'});
  const page = await context.newPage(), errores = [];
  page.on('pageerror', e => errores.push(e.message));
  let intentos = 0, liberar = null;
  await page.route(/\/driver\.js\.iife\.js/, async (r) => {
    intentos++;
    if (intentos === 1) return r.abort('failed');
    if (intentos === 2) await new Promise((ok) => { liberar = ok; });
    return r.continue();
  });
  try {
    await page.goto(base + ruta, {waitUntil: 'domcontentloaded'});
    const boton = page.locator('.dp-guia-boton');
    await boton.waitFor({state: 'attached', timeout: 20000});
    if (await boton.isHidden()) await page.locator('.dp-guia-aviso [data-guia="ahora-no"]').click();
    // (a) primer intento: descarga fallida, sin guía ni errores de página.
    await boton.click();
    // intentos y liberar cambian en el callback de page.route: se leen a través de una función en cada vuelta.
    const esperarA = async (cond) => {
      for (let i = 0; i < 50 && !cond(); i++) await page.waitForTimeout(100);
    };
    await esperarA(() => intentos >= 1);
    await page.waitForTimeout(800);
    assert.equal(await page.locator('.driver-popover').count(), 0, `${etiqueta}: con la descarga fallida aparece una guía`);
    // (b) segundo intento retenido; mientras, la pantalla pasa a móvil.
    await boton.click();
    await esperarA(() => liberar !== null);
    assert.ok(liberar, `${etiqueta}: el segundo clic no vuelve a pedir Driver.js (la carga fallida quedó cacheada)`);
    await page.setViewportSize({width: 390, height: 844});
    await page.waitForTimeout(300);
    liberar();
    await page.locator('.driver-popover-progress-text').waitFor({timeout: 15000});
    assert.ok((await page.evaluate(pasoActual)).visible, `${etiqueta}: tras cruzar el corte durante la descarga, el paso apunta a un bloque oculto`);
    // (c) hasta el último paso y cruzar el corte: se cierra sin marcarla vista.
    const total = await totalPasos(page);
    for (let i = 1; i < total; i++) {
      await esperarPaso(page, i);
      await page.locator('.driver-popover-next-btn').click();
    }
    await esperarPaso(page, total);
    await page.setViewportSize({width: 1280, height: 900});
    await page.locator('.driver-popover').waitFor({state: 'detached', timeout: 5000});
    assert.notEqual(await estadoZona(page, zona), 'visto', `${etiqueta}: cruzar el corte en el último paso da la guía por vista`);
    assert.deepEqual(errores, [], `${etiqueta}: errores de página`);
    console.log(`ok ${etiqueta}`);
  } catch (e) {
    fallos.push(e.message);
    console.error(`FALLO ${e.message}`);
  } finally {
    await context.close();
  }
}

// La explicación filtro a filtro se pide aparte; «Cerrar» no apaga la guía y la × queda dentro de su esquina.
async function probarDetalleYCierre(viewport) {
  const ruta = '/recomendaciones/', zona = 'catalogo', movil = viewport.width < 900, etiqueta = `detalle ${ruta} ${viewport.width}`;
  const context = await nuevoContexto(viewport, movil ? {hasTouch: true, isMobile: true} : {});
  const page = await context.newPage(), errores = [];
  page.on('pageerror', e => errores.push(e.message));
  const cajonModal = () => page.evaluate(() => Boolean(document.querySelector('dialog#catalogue-refine:modal')));
  try {
    await page.goto(base + ruta, {waitUntil: 'domcontentloaded'});
    const boton = page.locator('.dp-guia-boton');
    await boton.waitFor({state: 'attached', timeout: 20000});
    if (await boton.isHidden()) await page.locator('.dp-guia-aviso [data-guia="ahora-no"]').click();
    await boton.click();
    await esperarPaso(page, 1);
    await page.locator('.driver-popover .dp-guia-cerrar').click();
    await page.locator('.driver-popover').waitFor({state: 'detached', timeout: 5000});
    assert.ok(await boton.isVisible(), `${etiqueta}: «Cerrar» se lleva el botón «?»`);
    assert.notEqual(await estadoZona(page, zona), 'visto', `${etiqueta}: «Cerrar» da la guía por vista`);
    assert.notEqual(await estadoZona(page, 'todo'), 'no', `${etiqueta}: «Cerrar» apaga la guía`);
    await boton.click();
    const total = await totalPasos(page), mas = page.locator('.driver-popover .dp-guia-mas');
    let paso = 1;
    for (; paso < total; paso++) {
      await esperarPaso(page, paso);
      if (await mas.isVisible()) break;
      await page.locator('.driver-popover-next-btn').click();
    }
    assert.ok(await mas.isVisible(), `${etiqueta}: ningún paso ofrece la explicación filtro a filtro`);
    await mas.click();
    await esperarPaso(page, paso + 1);
    const largo = await totalPasos(page);
    assert.ok(largo > total, `${etiqueta}: pedir el detalle no añade pasos (${largo})`);
    if (movil) assert.ok(await cajonModal(), `${etiqueta}: el cajón de filtros no se abre para explicarlos`);
    for (let i = paso + 1; i < largo; i++) {
      await page.locator('.driver-popover-next-btn').click();
      await esperarPaso(page, i + 1);
      assert.ok((await page.evaluate(pasoActual)).visible, `${etiqueta}: el paso ${i + 1} apunta a un bloque oculto`);
    }
    assert.ok(!(await cajonModal()), `${etiqueta}: el cajón sigue abierto tras explicar los filtros`);
    const cruz = await page.evaluate(() => {
      const g = document.querySelector('.driver-popover').getBoundingClientRect();
      const x = document.querySelector('.driver-popover-close-btn').getBoundingClientRect();
      return {derecha: g.right - x.right, arriba: x.top - g.top};
    });
    assert.ok(cruz.derecha >= 0 && cruz.derecha < 16 && cruz.arriba >= 0 && cruz.arriba < 16, `${etiqueta}: la × no está en su esquina ${JSON.stringify(cruz)}`);
    assert.deepEqual(errores, [], `${etiqueta}: errores de página`);
    console.log(`ok ${etiqueta}: ${total} pasos, ${largo} con detalle`);
  } catch (e) {
    fallos.push(e.message);
    console.error(`FALLO ${etiqueta}: ${e.message}`);
  } finally {
    await context.close();
  }
}

// En el móvil, la ficha de un libro no se tapa sola: ni guía ni aviso, tampoco en la primera visita; queda el «?».
async function probarFichaMovil(ruta) {
  const etiqueta = `ficha en móvil ${ruta}`;
  const context = await browser.newContext({viewport: {width: 390, height: 844}, reducedMotion: 'reduce', hasTouch: true, isMobile: true});
  await guiaLocal(context);
  await context.addInitScript(() => {
    localStorage.setItem('nl-popup-ts', String(Date.now()));
    Object.defineProperty(Navigator.prototype, 'webdriver', {get: () => false});
  });
  const page = await context.newPage();
  try {
    await page.goto(base + ruta, {waitUntil: 'domcontentloaded'});
    await page.evaluate(() => document.querySelectorAll('[data-analytics-consent-banner]').forEach(e => e.remove()));
    await page.locator('.dp-guia-boton').waitFor({state: 'visible', timeout: 20000});
    await page.waitForTimeout(7000);
    assert.equal(await page.locator('.driver-popover, .dp-guia-aviso').count(), 0, `${etiqueta}: la guía o su aviso tapan la ficha`);
  } finally {
    await context.close();
  }
}

// Primera visita (P10-10, 19/12): sin nada guardado y con un navegador «humano» (navigator.webdriver falso), la guía
// se abre sola una vez; tras cerrarla, recargar no la vuelve a abrir. Con webdriver (resto de la QA) nunca se abre.
async function probarPrimeraVisita() {
  const ruta = '/recomendaciones/', etiqueta = `primera visita ${ruta}`;
  const context = await browser.newContext({viewport: {width: 1280, height: 900}, reducedMotion: 'reduce'});
  await guiaLocal(context);
  await context.addInitScript(() => {
    localStorage.setItem('nl-popup-ts', String(Date.now()));
    Object.defineProperty(Navigator.prototype, 'webdriver', {get: () => false});
  });
  const page = await context.newPage(), errores = [];
  page.on('pageerror', e => errores.push(e.message));
  try {
    await page.goto(base + ruta, {waitUntil: 'domcontentloaded'});
    // El banner de analítica retiene la guía hasta que se cierra (así debe ser); aquí se quita para no esperar.
    await page.evaluate(() => document.querySelectorAll('[data-analytics-consent-banner]').forEach(e => e.remove()));
    await page.locator('.driver-popover-progress-text').waitFor({timeout: 25000});
    assert.equal(await page.locator('.dp-guia-aviso').count(), 0, `${etiqueta}: además de abrirse sola, sale el aviso`);
    assert.equal(await estadoZona(page, 'primera'), 'hecha', `${etiqueta}: no deja constancia de que ya se abrió sola`);
    await page.keyboard.press('Escape');
    await page.locator('.driver-popover').waitFor({state: 'detached', timeout: 5000});
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.evaluate(() => document.querySelectorAll('[data-analytics-consent-banner]').forEach(e => e.remove()));
    await page.waitForTimeout(6500);
    assert.equal(await page.locator('.driver-popover').count(), 0, `${etiqueta}: se vuelve a abrir sola al recargar`);
    // «No volver a mostrar» dentro de la guía: la cierra, la apaga en toda la web y quita el botón «?».
    await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.evaluate(() => document.querySelectorAll('[data-analytics-consent-banner]').forEach(e => e.remove()));
    await page.locator('.driver-popover .dp-guia-nunca').click({timeout: 25000});
    await page.locator('.driver-popover').waitFor({state: 'detached', timeout: 5000});
    assert.equal(await estadoZona(page, 'todo'), 'no', `${etiqueta}: «No volver a mostrar» no apaga la guía`);
    assert.equal(await page.locator('.dp-guia-boton:visible').count(), 0, `${etiqueta}: sigue el botón «?» tras «No volver a mostrar»`);
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.waitForTimeout(6500);
    assert.equal(await page.locator('.driver-popover, .dp-guia-aviso').count(), 0, `${etiqueta}: vuelve tras «No volver a mostrar»`);
    assert.deepEqual(errores, [], `${etiqueta}: errores de página`);
    console.log(`ok ${etiqueta}`);
  } catch (e) {
    fallos.push(e.message);
    console.error(`FALLO ${e.message}`);
  } finally {
    await context.close();
  }
}

try {
  if (!filtro.length || filtro.includes('/recomendaciones/')) {
    await probarPrimeraVisita();
    await probarRobustez();
    await probarCarga();
    for (const ancho of [1280, 390]) await probarDetalleYCierre({width: ancho, height: 860});
  }
  const fichasPedidas = filtro.length ? filtro.filter(r => FICHAS[r]) : Object.keys(FICHAS);
  const todas = {...ZONAS, ...await resolverFichas(fichasPedidas)};
  const rutas = Object.entries(todas).filter(([r, z]) => !filtro.length || filtro.includes(r) || (FICHAS[z] && filtro.includes(z)));
  const ficha = rutas.find(([, z]) => z === 'ficha');
  if (ficha) await probarFichaMovil(ficha[0]);
  for (const viewport of [{width: 1280, height: 900}, {width: 390, height: 844}]) {
    for (const [ruta, zona] of rutas) await probar(ruta, zona, viewport);
  }
} finally {
  await browser.close();
}
if (fallos.length) {
  console.error(`${fallos.length} fallo(s) en la guía por zonas`);
  process.exit(1);
}
