// CLS del panel «Filtrar» en el móvil al cambiar fechas y páginas (24/12/2026).
// Hasta el 24/12 dialog#catalogue-refine iba pegado abajo con max-height: al escribir desde/hasta o elegir
// páginas=muy-larga cambiaba el número de filtros, el panel cambiaba de alto y su borde de arriba saltaba
// (CLS 0,46-0,65, peor ventana, en Pixel 7 e iPhone 13). Ahora tiene alto fijo y los filtros se desplazan dentro.
//
// Uso: node qa/panel-filtrar-cls.mjs [publicada|local|URL] [informe.json]
//   QA_CSS=ruta.css   sirve esa hoja en lugar de /assets/reading-catalogue.css (medir un arreglo sobre la publicada)
//   QA_CAPTURAS=dir   guarda capturas del panel (dentro del repo, p. ej. qa-artifacts/panel)
// Comprueba en Pixel 7, iPhone 13, 320 px y apaisado: CLS < 0,1 al cambiar fechas y páginas, alto del panel
// constante y pegado abajo, scroll interno, sin desborde horizontal, foco dentro y Escape, texto al 200 % y teclado
// (viewport reducido): el campo activo y «Ver N libros» se ven.
import fs from 'node:fs';
import path from 'node:path';
import { chromium, devices } from 'playwright';
import { rutaInforme, rutaSalidaSegura } from './lib/salida-qa.mjs';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const arg = process.argv[2] || 'publicada';
const BASE = BASES[arg] || arg;
const informe = process.argv[3] ? rutaInforme(process.argv[3]) : null;
const CSS = process.env.QA_CSS ? fs.readFileSync(process.env.QA_CSS, 'utf8') : null;
const CAPTURAS = process.env.QA_CAPTURAS ? rutaSalidaSegura(process.env.QA_CAPTURAS) : null;
const LISTADO = '/recomendaciones/';
const UMBRAL = 0.1;
const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

const PERFILES = [
  { nombre: 'Pixel 7', ...devices['Pixel 7'] },
  { nombre: 'iPhone 13', ...devices['iPhone 13'] },
  { nombre: '320', ...devices['iPhone SE'], viewport: { width: 320, height: 568 } },
  { nombre: 'apaisado', ...devices['Pixel 7 landscape'] },
];

const hallazgos = [];
const medidas = [];

async function medir(perfil) {
  const { nombre, ...ctxOpts } = perfil;
  const navegador = await chromium.launch();
  try {
    const ctx = await navegador.newContext(ctxOpts);
    const page = await ctx.newPage();
    const bug = (id, msg) => { hallazgos.push({ perfil: nombre, id, msg }); console.log(`  FALLO ${nombre} ${id}: ${msg}`); };
    if (CSS) await page.route('**/assets/reading-catalogue.css*', (r) => r.fulfill({ status: 200, contentType: 'text/css', body: CSS }));
    await page.addInitScript(() => {
      try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ }
      // Peor ventana de sesión (Core Web Vitals); __clsReset la vacía tras abrir el panel. Se lleva aparte la de los
      // del propio panel (__clsPanel) y la de los filtros dentro de él (__clsInterno): el listado de detrás también se recoloca.
      const ventanas = { todo: [0, 0, 0], panel: [0, 0, 0], interno: [0, 0, 0] };
      const CLAVE = { todo: '__cls', panel: '__clsPanel', interno: '__clsInterno' };
      const sumar = (k, e) => {
        const v = ventanas[k];
        if (v[0] && e.startTime - v[2] < 1000 && e.startTime - v[1] < 5000) v[0] += e.value; else { v[0] = e.value; v[1] = e.startTime; }
        v[2] = e.startTime;
        window[CLAVE[k]] = Math.max(window[CLAVE[k]], v[0]);
      };
      window.__clsReset = () => { window.__cls = 0; window.__clsPanel = 0; window.__clsInterno = 0; for (const k of ['todo', 'panel', 'interno']) ventanas[k] = [0, 0, 0]; window.__clsQuien = []; };
      window.__clsReset();
      new PerformanceObserver((l) => {
        for (const e of l.getEntries()) {
          if (e.hadRecentInput) continue;
          const nodos = (e.sources || []).map((s) => s.node).filter((x) => x && x.nodeType === 1);
          // panel: se mueve o cambia de alto el propio dialog (lo que arregla el alto fijo);
          // interno: se recolocan filtros dentro del panel (p. ej. grupos que se ocultan al quedarse sin libros).
          const panel = nodos.some((x) => x.matches('dialog#catalogue-refine'));
          const interno = !panel && nodos.some((x) => x.closest('dialog#catalogue-refine'));
          const n = nodos.find((x) => x.closest('dialog#catalogue-refine')) || nodos[0];
          window.__clsQuien.push(`${e.value.toFixed(3)} ${panel ? 'panel' : interno ? 'interno' : 'listado'}:${n ? n.tagName.toLowerCase() + '.' + String(n.className || '').trim().split(/\s+/)[0] : '?'} «${window.__qaPaso || ''}»`);
          sumar('todo', e);
          if (panel) sumar('panel', e);
          if (interno) sumar('interno', e);
        }
      }).observe({ type: 'layout-shift', buffered: true });
    });
    await page.goto(BASE + LISTADO, { waitUntil: 'load', timeout: 90000 });
    await page.waitForFunction(() => { const r = document.querySelector('[data-reading-catalogue]'); return r && !r.dataset.facetsPending && !r.dataset.cataloguePainting; }, null, { timeout: 30000 }).catch(() => null);
    await page.locator('[data-catalogue-refine-toggle]').first().tap().catch(() => page.locator('[data-catalogue-refine-toggle]').first().click());
    await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, { timeout: 8000 });
    await page.waitForFunction(() => document.querySelector('[data-catalogue-ready="true"]') && !document.querySelector('.catalogue-is-loading'), null, { timeout: 60000 }).catch(() => null);
    await pausa(1500);

    const caja = () => page.evaluate(() => {
      const d = document.querySelector('dialog#catalogue-refine');
      const r = d.getBoundingClientRect();
      return { top: Math.round(r.top), bottom: Math.round(r.bottom), alto: Math.round(r.height), vh: innerHeight, vw: document.documentElement.clientWidth,
        ancho: Math.round(r.width), scrollW: d.scrollWidth, clientW: d.clientWidth, scrollH: d.scrollHeight, clientH: d.clientHeight };
    });
    const foto = async (etiqueta) => { if (CAPTURAS) { fs.mkdirSync(CAPTURAS, { recursive: true }); await page.screenshot({ path: path.join(CAPTURAS, `${nombre.replace(/\s+/g, '-')}-${etiqueta}.png`) }); } };
    const inicial = await caja();
    await foto('abierto');
    if (Math.abs(inicial.bottom - inicial.vh) > 1) bug('panel-no-pegado-abajo', `borde inferior ${inicial.bottom} y viewport ${inicial.vh}`);
    if (inicial.scrollW > inicial.clientW + 1 || inicial.ancho > inicial.vw + 1) bug('panel-desborda', `scrollWidth ${inicial.scrollW} > ${inicial.clientW}`);
    const foco = await page.evaluate(() => document.querySelector('dialog#catalogue-refine').contains(document.activeElement));
    if (!foco) bug('foco-fuera', 'al abrir, el foco no está dentro del panel');

    const campo = (k) => page.locator(`[data-catalogue-refine] [data-filter=${k}]`).first();
    // Como una persona: abre las secciones de fechas y páginas antes de tocarlas (el panel ya no cambia de alto).
    await page.evaluate(() => { for (const k of ['desde', 'paginas']) document.querySelector(`[data-catalogue-refine] [data-filter=${k}]`)?.closest('details')?.setAttribute('open', ''); });
    await pausa(800);
    await page.evaluate(() => window.__clsReset());
    const altos = [inicial.alto];
    const fijar = (k, v) => campo(k).evaluate((x, val) => { x.value = val; x.dispatchEvent(new Event('input', { bubbles: true })); x.dispatchEvent(new Event('change', { bubbles: true })); }, v);
    const paso = async (accion, nombre = '') => { await page.evaluate((x) => { window.__qaPaso = x; }, nombre); await accion(); await pausa(1200); altos.push((await caja()).alto); };
    const pasos = [];
    if (await campo('desde').count()) {
      const alta = await campo('hasta').evaluate((x) => x.max).catch(() => '');
      const baja = await campo('desde').evaluate((x) => x.min).catch(() => '');
      if (alta) { pasos.push(`desde=${alta}`); await paso(() => fijar('desde', alta), `desde=${alta}`); await foto('desde'); await paso(() => fijar('desde', ''), 'desde vacío'); }
      if (baja) { pasos.push(`hasta=${baja}`); await paso(() => fijar('hasta', baja), `hasta=${baja}`); await paso(() => fijar('hasta', ''), 'hasta vacío'); }
    }
    const pag = campo('paginas');
    if (await pag.count() && await pag.evaluate((x) => [...x.options].some((o) => o.value === 'muy-larga' && !o.disabled))) {
      pasos.push('paginas=muy-larga');
      await paso(() => pag.selectOption('muy-larga'), 'paginas=muy-larga');
      await foto('muy-larga');
      await paso(() => pag.selectOption(''), 'paginas vacío');
    }
    const [cls, clsPanel, clsInterno, quien] = await page.evaluate(() => [window.__cls, window.__clsPanel, window.__clsInterno, window.__clsQuien.sort((a, b) => parseFloat(b) - parseFloat(a)).slice(0, 6).join('; ')]);
    const salto = Math.max(...altos) - Math.min(...altos);
    medidas.push({ perfil: nombre, clsPanel: Number(clsPanel.toFixed(3)), clsInterno: Number(clsInterno.toFixed(3)), clsTotal: Number(cls.toFixed(3)), alto: inicial.alto, viewport: inicial.vh, saltoAlto: salto, pasos });
    console.log(`  ${nombre}: CLS panel ${clsPanel.toFixed(3)}, interno ${clsInterno.toFixed(3)}, total ${cls.toFixed(3)} (${pasos.join(', ') || 'sin pasos'}); alto panel ${altos.join('/')} de ${inicial.vh}${quien ? '; mayores: ' + quien : ''}`);
    if (!pasos.length) bug('sin-campos', 'no se encontraron desde/hasta ni páginas en el panel');
    if (clsPanel >= UMBRAL) bug('cls-panel', `CLS del panel ${clsPanel.toFixed(3)} >= ${UMBRAL} al cambiar ${pasos.join(', ')} (${quien})`);
    // Los grupos que se quedan sin libros se ocultan y los de debajo suben (decisión de diseño pendiente, 24/12):
    // de momento se avisa; con QA_ESTRICTO=1 cuenta como fallo.
    if (clsInterno >= UMBRAL) {
      if (process.env.QA_ESTRICTO === '1') bug('cls-interno', `CLS dentro del panel ${clsInterno.toFixed(3)} >= ${UMBRAL} (${quien})`);
      else console.log(`  ${nombre}: aviso: CLS dentro del panel ${clsInterno.toFixed(3)} (grupos que se ocultan al quedarse sin libros)`);
    }
    if (salto > 2) bug('alto-cambia', `el alto del panel cambia ${salto}px (${altos.join('/')})`);
    if (inicial.scrollH <= inicial.clientH + 1 && altos.length) console.log(`  ${nombre}: aviso: el panel no necesita scroll (filtros caben)`);

    // Teclado: se enfoca «desde» y el viewport baja al 55 % (lo que deja libre un teclado en pantalla).
    if (await campo('desde').count()) {
      const vp = page.viewportSize();
      await campo('desde').focus();
      await page.setViewportSize({ width: vp.width, height: Math.round(vp.height * 0.55) });
      await pausa(500);
      await campo('desde').evaluate((x) => x.scrollIntoView({ block: 'nearest' }));
      await pausa(300);
      const geo = await page.evaluate(() => {
        const r = document.querySelector('[data-catalogue-refine] [data-filter=desde]').getBoundingClientRect();
        const ap = document.querySelector('[data-catalogue-refine] .catalogue-panel-apply, [data-catalogue-refine] [data-catalogue-apply]');
        const a = ap?.getBoundingClientRect();
        return { top: r.top, bottom: r.bottom, vh: innerHeight, apTop: a?.top ?? -1, apBottom: a?.bottom ?? 1e9 };
      });
      await foto('teclado');
      if (geo.top < 0 || geo.bottom > geo.vh + 1) bug('teclado-campo-oculto', `campo desde en y=${Math.round(geo.top)}..${Math.round(geo.bottom)} con alto ${geo.vh}`);
      if (geo.apTop < 0 || geo.apBottom > geo.vh + 1) bug('teclado-aplicar-oculto', `«Ver libros» en y=${Math.round(geo.apTop)}..${Math.round(geo.apBottom)} con alto ${geo.vh}`);
      // «Limpiar» va al final de los filtros: con el teclado abierto se alcanza desplazando el panel por dentro.
      const limpiar = await page.evaluate(() => {
        const b = document.querySelector('dialog#catalogue-refine .catalogue-filter-actions button');
        if (!b) return null;
        b.scrollIntoView({ block: 'nearest' });
        const r = b.getBoundingClientRect();
        return { top: r.top, bottom: r.bottom, vh: innerHeight, texto: b.textContent.trim() };
      });
      if (limpiar && (limpiar.top < 0 || limpiar.bottom > limpiar.vh + 1)) bug('teclado-limpiar-inalcanzable', `«${limpiar.texto}» en y=${Math.round(limpiar.top)}..${Math.round(limpiar.bottom)} con alto ${limpiar.vh}`);
      await page.setViewportSize(vp);
      await pausa(300);
    }

    // Texto al 200 %: sin desborde horizontal y «Ver libros» visible.
    await page.evaluate(() => { document.documentElement.style.fontSize = '200%'; });
    await pausa(500);
    const grande = await page.evaluate(() => {
      const d = document.querySelector('dialog#catalogue-refine');
      const ap = d.querySelector('.catalogue-panel-apply, [data-catalogue-apply]')?.getBoundingClientRect();
      return { scrollW: d.scrollWidth, clientW: d.clientWidth, apRight: ap?.right ?? 0, vw: document.documentElement.clientWidth, scrollH: d.scrollHeight, clientH: d.clientHeight };
    });
    await foto('texto-200');
    if (grande.scrollW > grande.clientW + 1) bug('texto200-desborda', `scrollWidth ${grande.scrollW} > ${grande.clientW}`);
    if (grande.apRight > grande.vw + 1) bug('texto200-aplicar-fuera', `«Ver libros» acaba en x=${Math.round(grande.apRight)} de ${grande.vw}`);
    if (grande.scrollH <= grande.clientH) bug('texto200-sin-scroll', 'con el texto al 200 % el panel no se desplaza por dentro');
    await page.evaluate(() => { document.documentElement.style.fontSize = ''; });

    // Escape cierra el panel.
    await page.keyboard.press('Escape');
    await pausa(400);
    if (await page.evaluate(() => document.querySelector('dialog#catalogue-refine')?.open)) bug('escape-no-cierra', 'Escape no cierra el panel');
  } finally {
    await navegador.close();
  }
}

for (const p of PERFILES) {
  console.log(`== ${p.nombre} @ ${BASE}${CSS ? ' (CSS local)' : ''}`);
  try { await medir(p); } catch (e) { hallazgos.push({ perfil: p.nombre, id: 'error', msg: String(e.message || e).slice(0, 200) }); console.log(`  ERROR ${e.message}`); }
}
console.log(`\n${hallazgos.length} fallo(s)`);
if (informe) fs.writeFileSync(informe, JSON.stringify({ base: BASE, fecha: new Date().toISOString(), medidas, hallazgos }, null, 2));
process.exit(hallazgos.length ? 1 : 0);
