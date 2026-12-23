// Recorrido de INTERACCION REAL en movil sobre el catalogo (/recomendaciones/) y una ficha (jefe12, 16/12/2026).
// Cada comprobacion es un invariante sobre el estado (no una captura): «la pestana activa <=> el listado esta en esa vista»,
// «el chip activo <=> las tarjetas cumplen el filtro», «tras Atras el estado visual coincide con el filtrado real».
// Emulacion por nombre (Pixel 7, iPhone 13). Base por nombre (publicada | local), sin URLs libres por CLI (regla Sonar).
// Uso: node qa/recorrido-bugs-movil.mjs [publicada|local] [informe.json]   (exit 1 si hay fallos; QA_VERBOSO=1 traza; QA_SOLO=filtros)
// Falsos positivos conocidos: <details> cerrado y dialogos modales cuentan como «no visible»: se mide con
// ancestros abiertos y solo sobre elementos del flujo principal.
import fs from 'node:fs';
import { chromium, devices } from 'playwright';
import { rutaInforme } from './lib/salida-qa.mjs';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const baseNombre = process.argv[2] || 'publicada';
if (!Object.hasOwn(BASES, baseNombre)) throw new Error('base: publicada | local');
const BASE = BASES[baseNombre];
const informe = process.argv[3] ? rutaInforme(process.argv[3]) : null;
const VERBOSO = process.env.QA_VERBOSO === '1';
// QA_SOLO=filtros: solo «Aplicar sin recarga» y «valores sin libros» (para depurar el panel sin el recorrido entero).
const SOLO_FILTROS = process.env.QA_SOLO === 'filtros';
const DISPOSITIVOS = ['Pixel 7', 'iPhone 13'];
const AFILIADO = 'davidporto-21';
const LISTADO = '/recomendaciones/';

const hallazgos = [];
const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

const LISTO = () => {
  const r = document.querySelector('[data-reading-catalogue]');
  return Boolean(r) && !r.dataset.facetsPending && !r.dataset.cataloguePainting;
};

// Estado visible del listado, leido del DOM tal como lo ve el lector.
const ESTADO = () => {
  const root = document.querySelector('[data-reading-catalogue]');
  if (!root) return { url: location.pathname + location.hash, textoRecuento: '', total: 0, n: 0, vista: null, generoBtn: null, q: '', generosTarjeta: [], titulos: [], chipsActivos: [], sinCatalogo: true };
  const texto = root.querySelector('[data-catalogue-count]')?.textContent || '';
  const total = Number((texto.match(/([\d.]+)/) || [])[1]?.replace(/\./g, '') || 0);
  const tarjetas = [...root.querySelectorAll('[data-catalogue-book]')].filter((c) => !c.hidden && c.getClientRects().length);
  // Vista efectiva: la del select oculto «Mostrar» (20/12: la barra es un conmutador, no pestañas).
  const vista = (r => (r.querySelector('[data-filter=estado]')?.value || (r.querySelector('input[data-filter=q]')?.value.trim() ? 'todos' : 'publicados')))(root);
  const generoBtn = root.querySelector('[data-genres-open] strong')?.textContent?.trim() || null;
  const q = root.querySelector('input[data-filter=q]')?.value || '';
  const generosTarjeta = tarjetas.map((c) => (c.dataset.genero || '').toLowerCase());
  return {
    url: location.pathname + location.hash,
    textoRecuento: texto.trim().slice(0, 80),
    total,
    n: tarjetas.length,
    vista,
    generoBtn,
    q,
    generosTarjeta,
    titulos: tarjetas.slice(0, 4).map((c) => c.dataset.title),
    chipsActivos: [...root.querySelectorAll('[data-catalogue-active] *')].map((e) => e.textContent.trim()).filter(Boolean),
  };
};

async function recorrer(nombreDisp) {
  const navegador = await chromium.launch();
  const ctx = await navegador.newContext({ ...devices[nombreDisp] });
  const page = await ctx.newPage();
  const errores = [];
  const http = [];
  const traza = [];
  const bug = (id, gravedad, msg, repro) => {
    const clave = `${nombreDisp}|${id}`;
    if (hallazgos.some((h) => h.clave === clave)) return;
    hallazgos.push({ clave, dispositivo: nombreDisp, id, gravedad, msg, repro: `${repro} [pasos: ${traza.slice(-6).join(' > ')}]` });
    console.log(`  BUG ${gravedad} ${id}: ${msg}`);
  };
  const paso = (t) => { traza.push(t); if (VERBOSO) console.log('   ·', t); page.evaluate((x) => { window.__qaPaso = x; }, t).catch(() => null); };
  await page.addInitScript(() => {
    try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ }
    // CLS como Core Web Vitals: la peor ventana de sesión (saltos a menos de 1 s, ventana de 5 s como mucho).
    // Hasta el 24/12 se sumaban todos los saltos de la página y un recorrido largo de filtros daba 0,8-0,96
    // sin que ninguna ventana real lo fuera; __clsSuma queda solo para diagnosticar.
    window.__cls = 0; window.__clsSuma = 0;
    let ventana = 0, inicio = 0, ultimo = 0;
    new PerformanceObserver((l) => {
      for (const e of l.getEntries()) {
        if (e.hadRecentInput) continue;
        window.__clsSuma += e.value;
        // Qué se movió: los saltos más grandes con su elemento, para que el hallazgo diga dónde mirar.
        const nodo = (e.sources || []).map((s) => s.node).find((n) => n && n.nodeType === 1);
        const quien = nodo ? `${nodo.tagName.toLowerCase()}${nodo.id ? '#' + nodo.id : ''}.${String(nodo.className || '').trim().split(/\s+/).slice(0, 2).join('.')}` : '?';
        (window.__clsDetalle ||= []).push({ v: e.value, quien, paso: window.__qaPaso || '' });
        if (ventana && e.startTime - ultimo < 1000 && e.startTime - inicio < 5000) ventana += e.value;
        else { ventana = e.value; inicio = e.startTime; }
        ultimo = e.startTime;
        if (ventana > window.__cls) window.__cls = ventana;
      }
    }).observe({ type: 'layout-shift', buffered: true });
  });
  page.on('pageerror', (e) => errores.push(`pageerror: ${e.message.slice(0, 160)}`));
  page.on('console', (m) => {
    if (m.type() === 'error' && !/goatcounter|Failed to load resource/.test(m.text())) errores.push(`console: ${m.text().slice(0, 160)}`);
  });
  page.on('response', (r) => {
    const u = r.url();
    if (r.status() >= 400 && !/goatcounter/.test(u)) http.push(`${r.status()} ${u.slice(0, 140)}`);
  });
  const esperar = (t = 20000) => page.waitForFunction(LISTO, null, { timeout: t }).catch(() => null);
  const estado = () => page.evaluate(ESTADO);

  // Invariante: recuento y tarjetas coherentes; vista activa coherente con el hash.
  const coherencia = async (donde) => {
    // el catalogo completo se hidrata tras el primer gesto (~3-6 s): se espera a que pestana y recuento se asienten
    await page.waitForFunction(() => {
      const r = document.querySelector('[data-reading-catalogue]');
      if (!r) return true;
      const m = /estado=(\w+)/.exec(location.hash);
      const v = (r.querySelector('[data-filter=estado]')?.value || (r.querySelector('input[data-filter=q]')?.value.trim() ? 'todos' : 'publicados'));
      return /\d/.test(r.querySelector('[data-catalogue-count]')?.textContent || '') && (v === (m ? m[1] : 'publicados') || r.querySelector('input[data-filter=q]')?.value);
    }, null, { timeout: 12000 }).catch(() => null);
    const s = await estado();
    if (s.total > 0 && s.n === 0) bug('recuento-sin-fichas', 'alta', `${donde}: recuento ${s.total} y 0 tarjetas visibles`, `${LISTADO} ${donde}`);
    if (s.total === 0 && s.n > 0 && !/Preparando|Cargando|…/.test(s.textoRecuento)) bug('fichas-sin-recuento', 'media', `${donde}: ${s.n} tarjetas con recuento 0 («${s.textoRecuento}»)`, `${LISTADO} ${donde}`);
    const m = /estado=(\w+)/.exec(s.url);
    if (s.q) return s; // con texto de busqueda la vista puede pasar a «todos» sin hash (se anota aparte)
    const esperada = m ? m[1] : 'publicados';
    if (s.vista && s.vista !== esperada) bug('pestana-incoherente-hash', 'alta', `${donde}: hash pide «${esperada}» y la pestana activa es «${s.vista}»`, `${LISTADO} ${donde}`);
    return s;
  };

  try {
    if (SOLO_FILTROS) {
      await aplicarSinRecarga(page, bug, paso, esperar, estado, nombreDisp);
      await valoresSinLibros(page, bug, paso, esperar, estado, nombreDisp);
      return;
    }
    // ---- carga y CLS ----
    await page.goto(BASE + LISTADO, { waitUntil: 'load' });
    await esperar();
    paso('carga');
    await pausa(1500);
    const cls = await page.evaluate(() => window.__cls);
    if (cls > 0.1) bug('cls-carga', 'media', `CLS ${cls.toFixed(3)} > 0,1 en la carga del listado`, `abrir ${LISTADO} en ${nombreDisp}`);
    const inicial = await coherencia('carga');
    if (inicial.vista !== 'publicados') bug('vista-inicial', 'media', `vista inicial «${inicial.vista}»`, LISTADO);

    // ---- pestañas al primer toque ----
    for (const v of ['proximos', 'novedades', 'todos']) {
      const ctx2 = await navegador.newContext({ ...devices[nombreDisp] });
      const p2 = await ctx2.newPage();
      await p2.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ } });
      await p2.goto(BASE + LISTADO, { waitUntil: 'load' });
      await p2.waitForTimeout(800); // primer toque real: sin esperar a la hidratacion completa
      const t0 = Date.now();
      // «todos» y «publicados» se alcanzan tocando el conmutador; novedades y próximos, por su enlace profundo.
      if (v === 'todos') await p2.locator('[data-catalogue-toggle]').tap();
      else await p2.evaluate((x) => { location.hash = 'estado=' + x; }, v);
      // hasta 15 s a que la vista pedida quede activa; el primer toque debe valer
      await p2.waitForFunction((x) => { const r = document.querySelector('[data-reading-catalogue]'); return (r.querySelector('[data-filter=estado]')?.value || (r.querySelector('input[data-filter=q]')?.value.trim() ? 'todos' : 'publicados')) === x; }, v, { timeout: 15000 }).catch(() => null);
      await p2.waitForFunction(LISTO, null, { timeout: 20000 }).catch(() => null);
      await p2.waitForTimeout(600);
      const s = await p2.evaluate(ESTADO);
      const tardo = Date.now() - t0;
      if (s.vista === v && tardo > 4000) bug(`pestana-lenta-${v}`, 'baja', `la pestana «${v}» tarda ${tardo} ms en activarse tras el primer toque`, `${LISTADO}, tocar «${v}» sin esperar`);
      paso(`pestana ${v} (primer toque)`);
      if (s.vista !== v) bug(`pestana-primer-toque-${v}`, 'alta', `al primer toque en «${v}» la pestana activa es «${s.vista}» (${s.textoRecuento}; url ${s.url})`, `${LISTADO}, tocar «${v}» sin esperar la hidratacion, en ${nombreDisp}`);
      else if (s.total > 0 && s.n === 0) bug(`pestana-vacia-${v}`, 'alta', `pestana «${v}»: recuento ${s.total} y 0 tarjetas`, `${LISTADO} tocar ${v}`);
      if (v === 'proximos' && s.n > 0) {
        const hoy = await p2.evaluate(() => [...document.querySelectorAll('[data-catalogue-book]')].filter((c) => !c.hidden && c.getClientRects().length).map((c) => c.dataset.published).filter(Boolean));
        const pasadas = hoy.filter((d) => d <= new Date().toISOString().slice(0, 10));
        if (pasadas.length) bug('proximos-con-publicados', 'media', `«Próximos» muestra ${pasadas.length} libros ya publicados (${pasadas[0]})`, `${LISTADO}#estado=proximos`);
      }
      await ctx2.close();
    }

    // ---- hoja de genero + teclado (viewport reducido) ----
    await page.goto(BASE + LISTADO, { waitUntil: 'load' });
    await esperar();
    const apertura = page.locator('[data-genres-open]').first();
    // Hoja de género retirada con las rutas de Amazon (#2695): sin botón no hay prueba de teclado.
    if (!(await apertura.count())) paso('hoja de genero retirada (#2695)');
    else {
    await apertura.scrollIntoViewIfNeeded();
    await apertura.tap();
    paso('abrir hoja de genero');
    const hoja = page.locator('dialog[open], [role=dialog]:visible').filter({ has: page.locator('[data-genres-search]') }).first();
    const buscaGenero = page.locator('[data-genres-search]').first();
    if (await buscaGenero.isVisible().catch(() => false)) {
      const vp = page.viewportSize();
      await buscaGenero.tap();
      await page.setViewportSize({ width: vp.width, height: Math.round(vp.height * 0.55) }); // teclado
      await pausa(400);
      const geo = await page.evaluate(() => {
        const i = document.querySelector('[data-genres-search]');
        const r = i.getBoundingClientRect();
        const lista = [...document.querySelectorAll('a[data-genre-name]')].find((a) => a.getClientRects().length);
        const l = lista?.getBoundingClientRect();
        return { inputBottom: r.bottom, inputTop: r.top, vh: innerHeight, vv: window.visualViewport?.height || innerHeight, listaTop: l?.top ?? null, listaBottom: l?.bottom ?? null };
      });
      paso('teclado simulado en hoja de genero');
      if (geo.inputBottom > geo.vh + 1 || geo.inputTop < 0) bug('hoja-genero-bajo-teclado', 'alta', `con teclado (alto ${geo.vh}) el buscador de genero queda en y=${Math.round(geo.inputTop)}..${Math.round(geo.inputBottom)}`, `${LISTADO}, abrir «Género», tocar el buscador, reducir viewport`);
      else if (geo.listaTop !== null && geo.listaTop >= geo.vh) bug('hoja-genero-lista-fuera', 'alta', `con teclado ninguna opcion de genero cabe en pantalla (primera en y=${Math.round(geo.listaTop)} de ${geo.vh})`, `${LISTADO}, hoja de genero con teclado`);
      await page.setViewportSize(vp);
      await buscaGenero.fill('');
    } else bug('hoja-genero-no-abre', 'alta', 'la hoja de genero no muestra su buscador tras tocar «Género»', `${LISTADO} tocar «Género»`);
    void hoja;
    }

    // `s` vive fuera del bloque de genero: el buscador y el orden lo reutilizan aunque la hoja no exista (#2695).
    let s;
    // elegir un chip de genero y comprobar filtrado, luego ir a ficha y volver (bfcache)
    if (!(await page.locator('a[data-genre-name]').count())) paso('chips de la hoja de genero retirados (#2695)');
    else {
    const chip = page.locator('a[data-genre-name]').filter({ hasText: /Fantas|Misterio|Romance|Historia/i }).first();
    const chipSel = (await chip.count()) ? chip : page.locator('a[data-genre-name]').first();
    const nombreGenero = await chipSel.getAttribute('data-genre-name');
    const urlAntes = page.url();
    await chipSel.tap().catch(() => bug('chip-genero-no-tocable', 'media', 'no se pudo tocar un genero de la hoja', LISTADO));
    await page.waitForLoadState('load').catch(() => null);
    await esperar();
    await pausa(800);
    paso(`genero ${nombreGenero}`);
    if (new URL(page.url()).pathname !== LISTADO) {
      paso('el genero navega a su pagina: ' + new URL(page.url()).pathname);
      const h1 = await page.evaluate(() => document.querySelector('h1')?.textContent?.trim() || '');
      if (!h1) bug('pagina-genero-sin-h1', 'media', 'la pagina de genero no tiene h1', page.url());
      const nTarj = await page.evaluate(() => document.querySelectorAll('[data-catalogue-book], .book-card, article, li a[href*="/libros/"]').length);
      if (!nTarj) bug('pagina-genero-vacia', 'alta', `la pagina de genero ${page.url()} no lista libros`, `${LISTADO}, hoja de genero, ${nombreGenero}`);
      await page.goBack({ waitUntil: 'load' }).catch(() => null);
      await esperar();
      s = await coherencia('atras tras genero');
      if (s.generoBtn && s.generoBtn !== 'Todos' && !/genero=/.test(s.url)) bug('chip-pegado-tras-atras', 'alta', `tras Atras el boton de genero dice «${s.generoBtn}» pero no hay filtro activo (${s.n} tarjetas, ${s.total} libros)`, `${LISTADO}, elegir genero, Atras`);
    } else {
      s = await coherencia(`genero ${nombreGenero}`);
      if (s.generoBtn && s.generoBtn !== 'Todos') {
      const incoherentes = new Set(s.generosTarjeta.filter((g) => g && !g.includes(String(nombreGenero).slice(0, 4)) && !String(nombreGenero).includes(g.slice(0, 4))));
      if (s.n && incoherentes.size === s.n) bug('chip-activo-listado-sin-filtrar', 'alta', `genero «${s.generoBtn}» activo pero ninguna tarjeta es de ese genero (${[...incoherentes].slice(0, 3)})`, `${LISTADO}, elegir ${nombreGenero}`);
      }
    }
    }

    // ---- buscador ----
    await page.goto(BASE + LISTADO, { waitUntil: 'load' });
    await esperar();
    const caja = page.locator('input[data-filter=q]').first();
    await caja.scrollIntoViewIfNeeded();
    await caja.tap();
    await caja.fill('quijote');
    await esperar();
    await pausa(1200);
    paso('buscar «quijote»');
    s = await coherencia('busqueda quijote');
    if (s.n > 0) {
      const fuera = await page.evaluate(() => [...document.querySelectorAll('[data-catalogue-book]')].filter((c) => !c.hidden && c.getClientRects().length).slice(0, 8).filter((c) => !/quijote/i.test(`${c.dataset.title} ${c.dataset.author}`)).length);
      if (fuera > 4) bug('busqueda-no-filtra', 'media', `buscar «quijote»: ${fuera} de 8 primeras tarjetas no lo contienen en titulo/autor`, `${LISTADO} buscar quijote`);
    } else bug('busqueda-sin-resultados', 'media', 'buscar «quijote» no devuelve nada', `${LISTADO} buscar quijote`);
    await caja.fill('zzqxjk-no-existe');
    await esperar();
    await pausa(1000);
    s = await estado();
    if (s.n > 0) bug('busqueda-vacia-con-fichas', 'alta', `busqueda imposible y aun hay ${s.n} tarjetas`, `${LISTADO} buscar texto inexistente`);
    await caja.fill('');
    await esperar();

    // ---- orden ----
    const ordenBtn = page.locator('[data-catalogue-mobile-sort]').first();
    if (await ordenBtn.isVisible().catch(() => false)) {
      await ordenBtn.tap();
      const sel = page.locator('dialog.catalogue-sort-sheet select').first();
      await sel.waitFor({ timeout: 5000 }).catch(() => bug('orden-no-abre', 'alta', 'la hoja de orden no se abre', LISTADO));
      if (await sel.count()) {
        const valores = await sel.evaluate((x) => [...x.options].filter((o) => !o.disabled && !o.hidden).map((o) => o.value));
        for (const val of valores.slice(0, 4)) {
          await ordenBtn.tap().catch(() => null);
          const sel2 = page.locator('dialog.catalogue-sort-sheet select').first();
          await sel2.waitFor({ timeout: 5000 }).catch(() => null);
          await sel2.selectOption(val).catch(() => null);
          await esperar();
          await pausa(500);
          paso(`orden ${val}`);
          s = await coherencia(`orden ${val}`);
          if (s.n === 0) bug(`orden-vacio-${val}`, 'alta', `orden «${val}» deja el listado vacio`, `${LISTADO} ordenar por ${val}`);
          const quedaHoja = await page.locator('dialog.catalogue-sort-sheet[open]').count();
          if (quedaHoja) bug('orden-hoja-no-cierra', 'media', 'la hoja de orden sigue abierta tras elegir', LISTADO);
        }
      }
    }

    // ---- paginacion ----
    await page.goto(BASE + LISTADO, { waitUntil: 'load' });
    await esperar();
    const sig = page.locator('.catalogue-pagination a', { hasText: 'Siguiente' }).first();
    if (await sig.count()) {
      const antes = await estado();
      await sig.scrollIntoViewIfNeeded();
      await sig.tap();
      await page.waitForLoadState('load').catch(() => null);
      await esperar();
      await pausa(600);
      paso('pagina siguiente');
      const despues = await coherencia('pagina 2');
      if (!/pagina\/2|pagina=2/.test(despues.url) && JSON.stringify(antes.titulos) === JSON.stringify(despues.titulos)) bug('paginacion-no-cambia', 'alta', 'Siguiente no cambia ni la URL ni las tarjetas', `${LISTADO} tocar Siguiente`);
      else if (JSON.stringify(antes.titulos) === JSON.stringify(despues.titulos)) bug('paginacion-mismas-fichas', 'alta', 'pagina 2 muestra las mismas primeras fichas que la 1', `${LISTADO} Siguiente`);
      const scrollY = await page.evaluate(() => scrollY);
      if (scrollY > 3000) bug('paginacion-scroll-lejos', 'baja', `tras paginar el scroll queda en y=${scrollY}`, `${LISTADO} Siguiente`);
      // Atras: el estado visual debe coincidir con el real
      await page.goBack({ waitUntil: 'load' }).catch(() => null);
      await esperar();
      await pausa(500);
      paso('atras desde pagina 2');
      const vuelta = await coherencia('atras desde pagina 2');
      // Pasada la medianoche el listado estático (generado ayer) y el índice que pinta el JS (fecha del lector)
      // difieren en los libros que salen hoy: el recuento cambia y la página 1 es otra con razón (24/12).
      if (vuelta.total !== antes.total) paso(`atras: recuento ${antes.total} -> ${vuelta.total} (cambio de día respecto al HTML generado)`);
      else if (JSON.stringify(vuelta.titulos) !== JSON.stringify(antes.titulos)) bug('atras-paginacion-estado', 'media', `tras Atras las fichas no son las de la pagina 1 (${vuelta.titulos[0]} vs ${antes.titulos[0]})`, `${LISTADO} Siguiente, Atras`);
    }

    // ---- ficha y volver atras (bfcache) con filtro activo ----
    await page.goto(`${BASE}${LISTADO}#estado=novedades`, { waitUntil: 'load' });
    await esperar();
    await pausa(800);
    const antesFicha = await coherencia('novedades antes de ficha');
    // la tarjeta «Ficha» abre pestana nueva (target=_blank): se comprueba aparte; la navegacion en la misma pestana
    // (para probar Atras/bfcache) va por un enlace de ficha sin target o, si no hay, por el enlace del titulo.
    const enlaceNueva = page.locator('[data-catalogue-book] a[href*="/recomendaciones/libros/"][target=_blank]').first();
    if (await enlaceNueva.count()) {
      await enlaceNueva.scrollIntoViewIfNeeded();
      const [popup] = await Promise.all([ctx.waitForEvent('page', { timeout: 10000 }).catch(() => null), enlaceNueva.tap()]);
      if (!popup) bug('ficha-pestana-nueva-no-abre', 'alta', 'el boton «Ficha» (target=_blank) no abre pestana', LISTADO);
      else {
        await popup.waitForLoadState('load').catch(() => null);
        paso('ficha en pestana nueva');
        await fichaChecks(popup, bug);
        await popup.close();
      }
    }
    const enlaceFicha = page.locator('[data-catalogue-book] a[href*="/recomendaciones/libros/"]:not([target=_blank])').first();
    if (await enlaceFicha.count()) {
      await enlaceFicha.scrollIntoViewIfNeeded();
      await enlaceFicha.tap();
      await page.waitForURL(/\/recomendaciones\/libros\//, { timeout: 15000 }).catch(() => bug('ficha-no-navega', 'alta', 'tocar una tarjeta no abre la ficha', LISTADO));
      paso('ficha ' + new URL(page.url()).pathname.slice(-40));
      await page.waitForLoadState('load').catch(() => null);
      await fichaChecks(page, bug);
      await page.goBack({ waitUntil: 'load' }).catch(() => null);
      await esperar();
      await pausa(900);
      paso('atras desde ficha');
      const trasAtras = await coherencia('atras desde ficha');
      if (trasAtras.vista !== antesFicha.vista) bug('chip-pegado-tras-atras', 'alta', `tras Atras desde la ficha la vista es «${trasAtras.vista}» y antes era «${antesFicha.vista}» (hash ${trasAtras.url})`, `${LISTADO}#estado=novedades, abrir ficha, Atras`);
      if (trasAtras.n === 0 && antesFicha.n > 0) bug('atras-ficha-vacio', 'alta', 'tras Atras desde la ficha el listado queda vacio', `${LISTADO}#estado=novedades, ficha, Atras`);
    }

    // ---- cajas de precio y compartir en el listado ----
    await page.goto(BASE + LISTADO, { waitUntil: 'load' });
    await esperar();
    const cajas = await page.evaluate((tag) => [...document.querySelectorAll('[data-catalogue-book] .catalogue-formats')].slice(0, 12).map((c) => ({
      titulo: c.getAttribute('aria-label')?.slice(0, 60),
      enlaces: [...c.querySelectorAll('a[href]')].map((a) => ({ href: a.href, rel: a.rel, target: a.target, texto: a.textContent.trim().slice(0, 40), amazon: /amazon\./.test(a.href), tag: new URL(a.href).searchParams.get('tag') === tag })),
    })), AFILIADO);
    for (const c of cajas) {
      for (const e of c.enlaces) {
        if (e.amazon && !e.tag) bug('enlace-amazon-sin-tag', 'alta', `enlace Amazon sin tag ${AFILIADO}: ${e.href.slice(0, 80)}`, `${LISTADO} caja «${c.titulo}»`);
        if (e.amazon && !/sponsored/.test(e.rel)) bug('enlace-amazon-sin-sponsored', 'media', `enlace Amazon sin rel=sponsored (${e.rel})`, `${LISTADO} caja «${c.titulo}»`);
        if (e.target === '_blank' && !/noopener/.test(e.rel)) bug('blank-sin-noopener', 'media', `target=_blank sin noopener: ${e.href.slice(0, 60)}`, `${LISTADO}`);
        if (/€/.test(e.texto) && !/\d,\d{2}\s?€/.test(e.texto)) bug('precio-formato', 'media', `precio con formato raro: «${e.texto}»`, `${LISTADO} caja «${c.titulo}»`);
        if (/NaN|undefined|null|0,00\s?€/.test(e.texto)) bug('precio-invalido', 'alta', `precio invalido: «${e.texto}»`, `${LISTADO} caja «${c.titulo}»`);
      }
    }
    if (!cajas.length) bug('sin-cajas-precio', 'media', 'ninguna tarjeta con caja de formatos/precios', LISTADO);
    const compartir = page.locator('[data-catalogue-book] button[data-share-url]').first();
    if (await compartir.count()) {
      await page.evaluate(() => { window.__compartido = null; navigator.share = async (d) => { window.__compartido = d; }; });
      await compartir.scrollIntoViewIfNeeded();
      await compartir.tap();
      await pausa(600);
      const resultado = await page.evaluate(() => ({ compartido: window.__compartido, aviso: document.querySelector('[role=status]:not([data-catalogue-count])')?.textContent || '' }));
      paso('compartir');
      if (!resultado.compartido) {
        const portapapeles = await page.evaluate(() => navigator.clipboard?.readText?.().catch(() => null)).catch(() => null);
        if (!portapapeles && !resultado.aviso) bug('compartir-sin-efecto', 'media', 'compartir no invoca navigator.share ni copia ni avisa', `${LISTADO} tocar compartir`);
      } else if (!/^https?:\/\//.test(resultado.compartido.url || '')) bug('compartir-url-relativa', 'media', `url compartida no absoluta: ${resultado.compartido.url}`, LISTADO);
    }

    // ---- enlaces a autor / editorial de una ficha real ----
    await page.goto(`${BASE}${LISTADO}`, { waitUntil: 'load' });
    const href = await page.evaluate(() => document.querySelector('[data-catalogue-book] a[href*="/recomendaciones/libros/"]')?.getAttribute('href'));
    if (href) {
      await page.goto(BASE + href, { waitUntil: 'load' });
      const enl = await page.evaluate(() => [...document.querySelectorAll('a[href*="/recomendaciones/autores/"],a[href*="/recomendaciones/editoriales/"]')].slice(0, 4).map((a) => a.getAttribute('href')));
      for (const e of enl) {
        const r = await ctx.request.get(BASE + e);
        if (r.status() >= 400) bug('enlace-autor-editorial-roto', 'alta', `${e} responde ${r.status()}`, `ficha ${href}`);
      }
      if (!enl.length) bug('ficha-sin-autor-editorial', 'baja', 'la ficha no enlaza a autor ni editorial', href);
    }

    // ---- casillas de filtro (pista samuel94) ----
    await page.goto(BASE + LISTADO, { waitUntil: 'load' });
    await esperar();
    await page.locator('[data-catalogue-refine-toggle]').tap().catch(() => null);
    await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, { timeout: 6000 }).catch(() => null);
    // Abrir el panel empieza a cargar el índice; mientras llega, «Tipo de libro» está oculto (hidden) y sus casillas no
    // se pueden tocar. Las primeras casillas caían en esa espera y daban «no se marca» falsos (23/12).
    await page.waitForFunction(() => document.querySelector('[data-catalogue-ready="true"]') && !document.querySelector('.catalogue-is-loading'), null, { timeout: 60000 }).catch(() => null);
    const casillas = await page.evaluate(() => [...document.querySelectorAll('[data-catalogue-refine] input[data-facet]')].map((i) => ({ f: i.dataset.facet, v: i.value, dis: i.disabled, oculta: Boolean(i.closest('label')?.hidden || i.closest('[data-facet-offstage]')) })));
    paso(`casillas: ${casillas.length}`);
    const muertas = casillas.filter((c) => c.dis);
    if (VERBOSO) console.log('   casillas deshabilitadas:', muertas.length, 'de', casillas.length);
    // invariante: tocar una casilla habilitada la marca, y el recuento/listado refleja el filtro; desmarcar lo revierte
    // Con las categorías de Amazon, el «Tipo de libro» antiguo (grupo) queda fuera de escena a propósito
    // (data-facet-offstage, build-reading-catalogue.py) y su sitio lo ocupa la faceta «tipo». Se prueba la que ve
    // una persona; hasta el 23/12 se tocaban las casillas ocultas de grupo y salían «no se marca» falsos.
    const F = casillas.some((c) => c.f === 'grupo' && !c.dis && !c.oculta) ? 'grupo' : 'tipo';
    const grupos = casillas.filter((c) => c.f === F && !c.dis && !c.oculta);
    paso(`faceta probada: ${F} (${grupos.length} casillas)`);
    await page.waitForFunction(() => /\d/.test(document.querySelector('[data-catalogue-count]')?.textContent || ''), null, { timeout: 15000 }).catch(() => null);
    for (const g of grupos) {
      const caja2 = page.locator(`[data-catalogue-refine] input[data-facet=${F}][value="${g.v}"]`);
      // 23/12: una casilla que ya no está en el panel tras el toque anterior agotaba los 30 s de isChecked y abortaba
      // todo el recorrido («recorrido-roto»); ahora es un hallazgo propio y se sigue con la siguiente.
      if (!(await caja2.count())) { bug(`casilla-desaparece-${g.v}`, 'baja', `la casilla ${F}=${g.v} ya no está en el panel tras tocar la anterior`, `${LISTADO}, Filtrar, recorrer ${F} en ${nombreDisp}`); continue; }
      const antes = await estado();
      // Como una persona: si la casilla está en una sección plegada («Tipo de libro»), primero se abre tocando su
      // título. Hasta el 23/12 el recorrido tocaba la casilla oculta y daba 15 falsos «no se marca» por dispositivo.
      const plegada = caja2.locator('xpath=ancestor::details[not(@open)][1]/summary');
      if (await plegada.count()) { await plegada.tap().catch(() => null); await pausa(400); }
      await caja2.evaluate((x) => x.scrollIntoView({ block: 'center' }));
      await caja2.locator('xpath=ancestor::label').tap().catch(() => null);
      await pausa(900);
      await esperar();
      const marcada = await caja2.isChecked({ timeout: 5000 }).catch(() => null);
      if (marcada === null) { bug(`casilla-desaparece-${g.v}`, 'baja', `la casilla ${F}=${g.v} desaparece al tocarla`, `${LISTADO}, Filtrar, tocar «${g.v}» en ${nombreDisp}`); continue; }
      const despues = await estado();
      paso(`casilla ${F}=${g.v} -> ${marcada}`);
      if (!marcada) { bug(`casilla-no-cambia-${g.v}`, 'media', `la casilla ${F}=${g.v} no se marca al tocarla (recuento ${antes.total} -> ${despues.total})`, `${LISTADO}, Filtrar, tocar «${g.v}» en ${nombreDisp}`); continue; }
      if (despues.total === antes.total && despues.total > 0) bug(`casilla-sin-efecto-${g.v}`, 'media', `${F}=${g.v} marcada pero el recuento sigue en ${antes.total}`, `${LISTADO}, Filtrar, marcar ${g.v}`);
      await caja2.locator('xpath=ancestor::label').tap().catch(() => null);
      await pausa(700);
      await esperar();
      const fin = await estado();
      if (fin.total !== antes.total) bug(`casilla-no-revierte-${g.v}`, 'media', `desmarcar ${F}=${g.v} deja el recuento en ${fin.total} (antes ${antes.total})`, `${LISTADO}, marcar y desmarcar ${g.v}`);
    }

    await aplicarSinRecarga(page, bug, paso, esperar, estado, nombreDisp);
    await valoresSinLibros(page, bug, paso, esperar, estado, nombreDisp);

    // ---- elementos fuera de pantalla y errores ----
    const fuera = await page.evaluate(() => {
      const vw = document.documentElement.clientWidth;
      return document.documentElement.scrollWidth > vw + 1 ? document.documentElement.scrollWidth - vw : 0;
    });
    if (fuera) bug('scroll-horizontal', 'media', `scroll horizontal de ${fuera}px en el listado`, LISTADO);
    const [clsFinal, clsSuma, clsTop] = await page.evaluate(() => [window.__cls, window.__clsSuma,
      (window.__clsDetalle || []).sort((a, b) => b.v - a.v).slice(0, 3).map((d) => `${d.v.toFixed(3)} ${d.quien} tras «${d.paso}»`).join('; ')]);
    if (clsFinal > 0.25) bug('cls-sesion', 'media', `CLS ${clsFinal.toFixed(3)} (peor ventana de sesión; suma de saltos ${clsSuma.toFixed(3)}). Mayores: ${clsTop}`, 'recorrido completo');
    for (const e of [...new Set(errores)]) bug(`consola-${e.slice(0, 40)}`, 'media', e, 'consola durante el recorrido');
    for (const h of [...new Set(http)]) bug(`http-${h.slice(0, 40)}`, 'media', `respuesta ${h}`, 'red durante el recorrido');
  } catch (e) {
    bug('recorrido-roto', 'alta', `el recorrido lanzo ${String(e.message).split('\n')[0].slice(0, 200)}`, traza.join(' > '));
  } finally {
    await ctx.close().catch(() => null);
    await navegador.close().catch(() => null);
  }
}

// Como una persona: si el control está en una sección plegada del panel, primero se toca su título.
async function desplegar(loc) {
  const plegada = loc.locator('xpath=ancestor::details[not(@open)][1]/summary');
  if (await plegada.count()) { await plegada.tap().catch(() => null); await pausa(400); }
  await loc.evaluate((x) => x.scrollIntoView({ block: 'center' })).catch(() => null);
}

// Abre el panel «Filtrar» y espera a que el índice completo esté pintado (mismas esperas que las casillas).
async function abrirPanel(page, esperar) {
  await page.goto(BASE + LISTADO, { waitUntil: 'load' });
  await esperar();
  await page.locator('[data-catalogue-refine-toggle]').tap().catch(() => null);
  await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, { timeout: 6000 }).catch(() => null);
  await page.waitForFunction(() => document.querySelector('[data-catalogue-ready="true"]') && !document.querySelector('.catalogue-is-loading'), null, { timeout: 60000 }).catch(() => null);
  await page.waitForFunction(() => /\d/.test(document.querySelector('[data-catalogue-count]')?.textContent || ''), null, { timeout: 15000 }).catch(() => null);
}

// ---- «Aplicar filtros» / «Ver resultados» no recargan la página (fila 024, 23/12) ----
// Invariante: filtrar en móvil es en la misma página. Se cuenta cada evento «load» y se deja una marca en window:
// si al pulsar el botón hay un load nuevo o la marca desaparece, el formulario se ha enviado y la página ha recargado.
async function aplicarSinRecarga(page, bug, paso, esperar, estado, nombreDisp) {
  await abrirPanel(page, esperar);
  let cargas = 0;
  const alCargar = () => { cargas += 1; };
  page.on('load', alCargar);
  try {
    const botones = [['aplicar-filtros', 'form.catalogue-filters button[type=submit]'], ['ver-resultados', '[data-catalogue-apply]']];
    for (const [nombre, css] of botones) {
      if (!(await page.evaluate(() => document.querySelector('[data-catalogue-refine]')?.open))) {
        await page.locator('[data-catalogue-refine-toggle]').tap().catch(() => null);
        await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, { timeout: 6000 }).catch(() => null);
      }
      // Un filtro real puesto antes de Aplicar: la primera extensión con libros.
      const pag = page.locator('[data-catalogue-refine] select[data-filter=paginas]').first();
      if (await pag.count()) {
        const v = await pag.evaluate((x) => [...x.options].find((o) => o.value && !o.disabled && o.value !== x.value)?.value || '');
        if (v) { await desplegar(pag); await pag.selectOption(v, { timeout: 5000 }).catch(() => null); await esperar(); }
      }
      const boton = page.locator(css).first();
      if (!(await boton.count())) { bug(`aplicar-falta-${nombre}`, 'media', `no hay botón ${css} en el panel`, `${LISTADO}, Filtrar`); continue; }
      const antes = await estado();
      cargas = 0;
      await page.evaluate(() => { window.__sinRecarga = 'marca'; });
      await boton.evaluate((x) => x.scrollIntoView({ block: 'center' })).catch(() => null);
      await boton.tap().catch(() => null);
      await pausa(1500);
      await esperar();
      const marca = await page.evaluate(() => window.__sinRecarga).catch(() => null);
      const despues = await estado();
      paso(`${nombre}: cargas=${cargas} marca=${marca}`);
      if (cargas || marca !== 'marca') bug(`aplicar-recarga-${nombre}`, 'alta', `pulsar «${nombre}» recarga la página (${cargas} load, ${antes.url} -> ${despues.url})`, `${LISTADO}, Filtrar, elegir páginas, ${nombre} en ${nombreDisp}`);
      else if (!despues.total && antes.total) bug(`aplicar-vacia-${nombre}`, 'alta', `tras «${nombre}» el listado queda a 0`, `${LISTADO}, Filtrar, ${nombre}`);
      const abierto = await page.evaluate(() => document.querySelector('[data-catalogue-refine]')?.open);
      if (abierto) bug(`aplicar-no-cierra-${nombre}`, 'media', `«${nombre}» no cierra el panel en móvil`, `${LISTADO}, Filtrar, ${nombre}`);
    }
  } finally {
    page.off('load', alCargar);
  }
}

// ---- valores de filtro sin libros: desactivados, no pulsables (fila 024, 23/12) ----
// Invariante: lo que una persona puede tocar en el panel da al menos un libro con el resto de filtros.
// Casillas y «Solo mostrar»: se lee su recuento pintado. Páginas: se elige cada extensión habilitada.
// Precio y fechas: el extremo que permiten min/max (con 1 € de margen por el redondeo) tiene que dar libros.
async function valoresSinLibros(page, bug, paso, esperar, estado, nombreDisp) {
  await abrirPanel(page, esperar);
  const repro = `${LISTADO}, Filtrar en ${nombreDisp}`;
  const vivas = await page.evaluate(() => {
    const visible = (x) => x && !x.hidden && !x.closest('[hidden], [data-facet-offstage]');
    const casillas = [...document.querySelectorAll('[data-catalogue-refine] input[data-facet]')]
      .filter((b) => !b.disabled && !b.checked && visible(b.closest('label')) && b.closest('label').dataset.count === '0')
      .map((b) => `${b.dataset.facet}=${b.value}`);
    const solo = [...document.querySelectorAll('input[data-show-only]')].filter((s) => {
      const b = document.querySelector(`[data-catalogue-refine] input[data-facet][value="${CSS.escape(s.value)}"]`);
      return !s.disabled && !s.checked && visible(s.closest('label')) && b?.closest('label')?.dataset.count === '0';
    }).map((s) => `solo=${s.value}`);
    return [...casillas, ...solo];
  });
  paso(`valores con 0 libros pulsables: ${vivas.length}`);
  for (const v of vivas) bug(`valor-vacio-pulsable-${v}`, 'media', `«${v}» tiene 0 libros y se puede pulsar`, repro);

  const base = (await estado()).total;
  const probar = async (nombre, poner, quitar) => {
    await poner();
    await pausa(500);
    await esperar();
    const s = await estado();
    paso(`${nombre} -> ${s.total}`);
    if (base && !s.total) bug(`valor-vacio-pulsable-${nombre}`, 'media', `«${nombre}» se puede elegir y deja 0 libros (con todo el catálogo: ${base})`, repro);
    await quitar();
    await pausa(300);
    await esperar();
  };
  const pag = page.locator('[data-catalogue-refine] select[data-filter=paginas]').first();
  if (await pag.count()) {
    const opciones = await pag.evaluate((x) => [...x.options].filter((o) => o.value && !o.disabled && !o.hidden).map((o) => o.value));
    await desplegar(pag);
    for (const v of opciones) await probar(`paginas=${v}`, () => pag.selectOption(v, { timeout: 5000 }), () => pag.selectOption('', { timeout: 5000 }));
  }
  const campo = (k) => page.locator(`[data-catalogue-refine] input[data-filter=${k}]`).first();
  const fijar = (k, v) => campo(k).evaluate((x, val) => {
    x.value = val; x.dispatchEvent(new Event('input', { bubbles: true })); x.dispatchEvent(new Event('change', { bubbles: true }));
  }, v);
  if (await campo('precio_min').count()) {
    const { min, max } = await campo('precio_min').evaluate((x) => ({ min: Number(x.min), max: Number(x.max) }));
    if (max && max < 100000) {
      await probar(`precio_min=${max - 1}`, () => fijar('precio_min', String(max - 1)), () => fijar('precio_min', ''));
      await probar(`precio_max=${min + 1}`, () => fijar('precio_max', String(min + 1)), () => fijar('precio_max', ''));
    }
  }
  if (await campo('desde').count()) {
    const alta = await campo('hasta').evaluate((x) => x.max).catch(() => '');
    const baja = await campo('desde').evaluate((x) => x.min).catch(() => '');
    if (alta && alta !== '2100-12-31') await probar(`desde=${alta}`, () => fijar('desde', alta), () => fijar('desde', ''));
    if (baja && baja !== '1000-01-01') await probar(`hasta=${baja}`, () => fijar('hasta', baja), () => fijar('hasta', ''));
  }
}

async function fichaChecks(page, bug) {
  const f = await page.evaluate((tag) => {
    const vw = document.documentElement.clientWidth;
    const compra = [...document.querySelectorAll('a[href*="amazon."]')].map((a) => ({ href: a.href, tag: new URL(a.href).searchParams.get('tag') === tag, rel: a.rel }));
    return { compra, h1: document.querySelector('h1')?.textContent?.trim() || '', desborda: document.documentElement.scrollWidth > vw + 1 };
  }, AFILIADO);
  if (!f.h1) bug('ficha-sin-h1', 'media', 'la ficha no tiene h1', page.url());
  if (f.desborda) bug('ficha-scroll-horizontal', 'media', 'la ficha desborda en horizontal', page.url());
  for (const c of f.compra) if (!c.tag) bug('ficha-amazon-sin-tag', 'alta', `enlace de compra sin tag: ${c.href.slice(0, 80)}`, page.url());
}

for (const d of DISPOSITIVOS) {
  console.log(`== ${d} @ ${baseNombre}`);
  await recorrer(d);
}
const salida = hallazgos.map(({ clave, ...r }) => r);
console.log(`\n${salida.length} hallazgo(s)`);
if (informe) {
  fs.writeFileSync(informe, JSON.stringify({ base: baseNombre, fecha: new Date().toISOString(), hallazgos: salida }, null, 2));
}
process.exit(salida.length ? 1 : 0);
