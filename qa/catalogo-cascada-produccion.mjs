#!/usr/bin/env node
// QA de los filtros en cascada del catálogo (David, 22/12; #2701, #2717, #2728) contra una URL real.
// Uso: node qa/catalogo-cascada-produccion.mjs [url] [--json salida.json] [--js assets/reading-catalogue.js] [--solo Pixel 7]
// --js sirve ese fichero local en lugar del JS del catálogo publicado: prueba un arreglo con los datos reales antes de desplegar.
// Comprueba en escritorio, Pixel 7 e iPhone 13:
//  1) Novela baja directa a géneros (faceta gen), no a tipos; los hermanos del grupo (Poesía, Teatro) van marcados.
//  2) Quitar el último chip vuelve al nivel anterior (mismo recuento y camino), no a todo el catálogo.
//  3) Ninguna faceta sale dos veces (ni en los hijos ni en los chips de la página).
//  4) El recuento de cada hijo coincide con los libros que salen al pulsarlo.
//  5) La URL cambia con el filtro y Atrás/Adelante restauran camino y recuento.
// Sale con código 1 si algo falla. No toca nada del sitio: solo lee.
import { chromium, webkit, devices } from 'playwright';
import { writeFileSync, readFileSync, existsSync } from 'node:fs';
import { rutaSalidaSegura } from './lib/salida-qa.mjs';

// Géneros de primer nivel de Novela y nombres de los grupos de arriba, según config/generos-jerarquia.json (ADR 0012).
const cfg = JSON.parse(readFileSync(new URL('../config/generos-jerarquia.json', import.meta.url), 'utf8'));
const NOVELA_GEN = new Set((cfg.tipos.find(t => t.slug === 'novela')?.grupos || []).map(g => g.nombre));
const GRUPOS = new Set(cfg.fila_arriba.map(g => g.nombre));

const args = process.argv.slice(2);
const URL_ = args.find(a => a.startsWith('http')) || 'https://davidportodiaz.com/recomendaciones/';
const opt = k => args.includes(k) ? args[args.indexOf(k) + 1] : '';
const jsonArg = opt('--json'), jsonOut = jsonArg ? rutaSalidaSegura(jsonArg) : '', localJs = opt('--js'), solo = opt('--solo');
const DEVICES = [
  {name: 'escritorio', engine: chromium, ctx: {viewport: {width: 1366, height: 900}}},
  {name: 'Pixel 7', engine: chromium, ctx: devices['Pixel 7']},
  {name: 'iPhone 13', engine: existsSync(webkit.executablePath()) ? webkit : chromium, ctx: devices['iPhone 13']},
];
const num = s => Number(String(s || '').replace(/\D/g, '')) || 0;

async function settle(p) {
  // El recuento se recalcula en cliente (a veces tras cargar trozos): espera a que deje de cambiar.
  let last = '', same = 0;
  for (let i = 0; i < 60 && same < 3; i++) {
    await p.waitForTimeout(150);
    const now = await p.evaluate(() => (document.querySelector('[data-catalogue-count]')?.textContent || '') + '|' + location.href + '|' + (document.querySelector('[data-catalogue-cascade]')?.textContent || ''));
    same = now === last ? same + 1 : 0; last = now;
  }
}
const state = p => p.evaluate(() => {
  const c = document.querySelector('[data-catalogue-cascade]');
  const kids = c && !c.hidden ? [...c.querySelectorAll('.catalogue-cascade__kid')].map(b => ({name: b.firstChild.textContent.trim(), n: b.querySelector('small')?.textContent || '', sibling: b.dataset.routeSibling || ''})) : [];
  const path = c && !c.hidden ? [...c.querySelectorAll('.catalogue-cascade__chip span:first-child')].map(s => s.textContent.trim()) : [];
  const chips = [...document.querySelectorAll('.catalogue-chip span:first-child')].filter(s => s.offsetParent !== null).map(s => s.textContent.trim());
  return {url: location.pathname + location.search + location.hash, count: document.querySelector('[data-catalogue-count]')?.textContent.trim() || '', path, kids, chips, more: Boolean(c?.querySelector('.catalogue-cascade__more[aria-expanded="false"]'))};
});
const facetNames = p => p.evaluate(() => {
  const out = {};
  for (const b of document.querySelectorAll('input[data-facet]')) {
    const k = b.dataset.facet; const t = (b.nextElementSibling?.textContent || b.value).trim();
    (out[k] ||= []).push(t);
  }
  return out;
});
const expandAll = async p => { const m = p.locator('[data-catalogue-cascade] .catalogue-cascade__more[aria-expanded="false"]'); if (await m.count()) { await m.first().click(); await settle(p); } };
const clickKid = async (p, name) => { await expandAll(p); await p.locator('[data-catalogue-cascade] .catalogue-cascade__kid').filter({hasText: name}).first().click(); await settle(p); };
const dropLast = async p => { await p.locator('[data-catalogue-cascade] .catalogue-cascade__chip').last().click(); await settle(p); };
const pickGroup = async (p, value) => {
  const box = p.locator(`.catalogue-show-only--grandes input[value="${value}"]`);
  const label = p.locator(`.catalogue-show-only--grandes label:has(input[value="${value}"])`);
  if (await label.isVisible()) await label.click(); else await box.check({force: true});
  await settle(p);
};
const dupes = list => list.filter((x, i) => list.indexOf(x) !== i);

async function runDevice(d) {
  const fails = [], notes = [];
  const fail = (caso, msg, extra) => fails.push({caso, msg, ...(extra ? {extra} : {})});
  const browser = await d.engine.launch();
  try {
    const ctx = await browser.newContext({...d.ctx});
    if (localJs) await ctx.route(/\/assets\/reading-catalogue\.js(\?|$)/, r => r.fulfill({contentType: 'application/javascript; charset=utf-8', body: readFileSync(localJs, 'utf8')}));
    await ctx.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
    const p = await ctx.newPage();
    await p.goto(URL_, {waitUntil: 'networkidle', timeout: 90000});
    await settle(p);
    const base = await state(p);
    const facets = await facetNames(p);
    const groups = await p.$$eval('.catalogue-show-only--grandes input', xs => xs.map(x => x.value));
    notes.push(`catálogo: ${base.count}; grupos: ${groups.length}`);
    const genSet = new Set(facets.gen || []), tipoSet = new Set(facets.tipo || []);

    for (const g of groups) try {
      await pickGroup(p, g);
      const lvl1 = await state(p);
      if (!lvl1.path.length) { fail(g, 'elegir el grupo no muestra camino'); continue; }
      if (lvl1.url === base.url) fail(g, 'la URL no refleja el grupo');
      await expandAll(p);
      const all1 = await state(p);
      const d1 = dupes(all1.kids.map(k => k.name)); if (d1.length) fail(g, 'hijos repetidos', d1);
      const dc = dupes(all1.chips); if (dc.length) fail(g, 'chips repetidos en la página', dc);
      // 1) Novela: hijos (no hermanos) deben ser sus géneros de primer nivel, nunca otros grupos/tipos del catálogo.
      if (g === 'novela') {
        const own = all1.kids.filter(k => !k.sibling);
        const ajenos = own.filter(k => !NOVELA_GEN.has(k.name) || GRUPOS.has(k.name));
        if (ajenos.length) fail(g, 'Novela ofrece hijos que no son géneros de novela', ajenos.map(k => k.name));
        notes.push(`Novela → ${own.length} géneros + hermanos [${all1.kids.filter(k => k.sibling).map(k => k.name).join(', ')}]`);
      }
      // 4) Recuento de cada hijo = libros al pulsarlo; 2) quitar el chip vuelve a este nivel.
      for (const k of all1.kids) {
        await clickKid(p, k.name);
        const s2 = await state(p);
        if (num(s2.count) !== num(k.n)) fail(g, `recuento de «${k.name}»: hijo ${k.n}, al pulsar ${s2.count}`);
        if (dupes(s2.chips).length) fail(g, `chips repetidos tras «${k.name}»`, dupes(s2.chips));
        if (dupes(s2.kids.map(x => x.name)).length) fail(g, `hijos repetidos bajo «${k.name}»`, dupes(s2.kids.map(x => x.name)));
        // Un nivel más (primer nieto) para probar el chip del tercer nivel.
        if (s2.kids.length && !k.sibling && all1.kids.indexOf(k) === 0) {
          const gk = s2.kids[0];
          await clickKid(p, gk.name);
          const s3 = await state(p);
          if (num(s3.count) !== num(gk.n)) fail(g, `recuento de «${k.name} › ${gk.name}»: ${gk.n} vs ${s3.count}`);
          // 5) Atrás / Adelante.
          await p.goBack(); await settle(p);
          const back = await state(p);
          if (back.url !== s2.url || back.count !== s2.count || back.path.join('›') !== s2.path.join('›')) fail(g, 'Atrás no restaura el nivel anterior', {esperado: [s2.url, s2.count, s2.path], visto: [back.url, back.count, back.path]});
          await p.goForward(); await settle(p);
          const fwd = await state(p);
          if (fwd.url !== s3.url || fwd.count !== s3.count || fwd.path.join('›') !== s3.path.join('›')) fail(g, 'Adelante no restaura el nivel', {esperado: [s3.url, s3.count, s3.path], visto: [fwd.url, fwd.count, fwd.path]});
          await dropLast(p);
          const up = await state(p);
          if (up.count !== s2.count || up.path.join('›') !== s2.path.join('›')) fail(g, 'quitar el chip del 3.er nivel no vuelve al 2.º', {esperado: [s2.count, s2.path], visto: [up.count, up.path]});
        }
        await dropLast(p);
        const back1 = await state(p);
        if (back1.count !== lvl1.count || back1.path.join('›') !== lvl1.path.join('›')) {
          fail(g, `quitar «${k.name}» no vuelve al grupo`, {esperado: [lvl1.count, lvl1.path], visto: [back1.count, back1.path]});
          await pickGroup(p, g);
        }
      }
      await dropLast(p);
      const root = await state(p);
      // El recuento inicial viene del HTML pregenerado; el del cliente puede diferir en unos pocos libros (24/12: 24.161 frente a 24.163).
      const diff = Math.abs(num(root.count) - num(base.count));
      if (root.path.length || !(await p.locator('.catalogue-show-only--grandes').isVisible()) || diff > num(base.count) * 0.001) fail(g, 'quitar el grupo no vuelve al catálogo', {inicial: base.count, visto: [root.count, root.path]});
      else if (diff && !notes.some(n => n.startsWith('recuento sin filtros'))) notes.push(`recuento sin filtros: HTML ${base.count}, cliente ${root.count}`);
    } catch (e) {
      fail(g, 'error: ' + String(e && e.message || e).split(String.fromCharCode(10))[0]);
      await p.goto(URL_, {waitUntil: 'networkidle', timeout: 90000}); await settle(p);
    }
    await ctx.close();
  } catch (e) {
    fail('ejecución', String(e && e.message || e).split('\n')[0]);
  } finally {
    await browser.close();
  }
  return {device: d.name, ok: !fails.length, fails, notes};
}

const results = [];
for (const d of DEVICES.filter(x => !solo || x.name === solo)) {
  const r = await runDevice(d);
  results.push(r);
  console.log(`${r.ok ? 'OK ' : 'FALLO'} ${r.device}${d.engine === webkit ? ' (webkit)' : ''}: ${r.notes.join(' · ')}`);
  for (const f of r.fails.slice(0, 15)) console.log(`   - [${f.caso}] ${f.msg}${f.extra ? ' ' + JSON.stringify(f.extra) : ''}`);
  if (r.fails.length > 15) console.log(`   … ${r.fails.length - 15} fallos más`);
}
if (localJs) console.log(`(JS local: ${localJs})`);
if (jsonOut) writeFileSync(jsonOut, JSON.stringify({url: URL_, js: localJs || 'publicado', fecha: new Date().toISOString(), results}, null, 2));
process.exit(results.every(r => r.ok) ? 0 : 1);
