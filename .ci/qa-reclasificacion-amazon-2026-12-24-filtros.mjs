// QA 24/12 en producción: filtros de primer nivel (Tipo de libro = «grande») del catálogo tras la reclasificación.
// Uso: node .local/qa/filtros.mjs  (lee .local/qa/idx.json y .local/qa/rec.html ya descargados)
import { chromium } from 'playwright';
import fs from 'node:fs';
// Producción aún no marca data-catalogue-ready (qa/lib/catalogo-listo.mjs es del 24/12): recuento quieto 1,5 s.
async function catalogoListo(page, { timeout = 60000 } = {}) {
  const fin = Date.now() + timeout; let last = null, since = Date.now();
  while (Date.now() < fin) {
    const now = await page.evaluate(() => (document.querySelector('[data-catalogue-count]')?.textContent || '') + '|' + [...document.querySelectorAll('li.catalogue-card')].filter(c => !c.hidden && c.offsetParent !== null).slice(0, 3).map(c => c.dataset.bookId) + '|' + !!document.querySelector('.catalogue-is-loading'));
    if (now !== last) { last = now; since = Date.now(); } else if (Date.now() - since > 1500 && !now.endsWith('true')) return;
    await page.waitForTimeout(250);
  }
  throw new Error('catálogo sin asentar');
}
const HOY = '2026-12-24';

const ORIGIN = 'https://davidportodiaz.com';
const idx = JSON.parse(fs.readFileSync('.local/qa/idx.json', 'utf8'));
const html = fs.readFileSync('.local/qa/rec.html', 'utf8');
const R = JSON.parse(html.match(/<script type="application\/json" data-catalogue-routes>([\s\S]*?)<\/script>/)[1]);
const FAC = ['tipo', 'gen', 'sub', 'grande'];
const local = JSON.parse(fs.readFileSync('data/reading-amazon-rutas.json', 'utf8'));
const valid = new Set([...Object.values(local.nombres.tipo), ...Object.values(local.nombres.gen), ...Object.values(local.nombres.sub || {}),
  ...Object.values(local.migas_nombres?.tipo || {}), ...Object.values(local.migas_nombres?.gen || {}), ...local.grandes.map(g => g[1]), 'De 0 a 2 años', 'De 3 a 5 años', 'De 6 a 8 años', 'De 9 a 12 años', 'Edad sin indicar', 'Juvenil (desde 12 años)']);

// Libros del índice: rutas decodificadas, grupo antiguo.
const col = (c, i) => (idx.dict[c] ? idx.dict[c][idx.columns[c][i]] : idx.columns[c][i]);
const routeOf = i => Object.fromEntries(R.routes[i].split('|').map((p, k) => [FAC[k], p ? p.split(',').map(x => R.names[FAC[k]][+x][0]) : []]));
const books = new Map();
for (let i = 0; i < idx.total; i++) {
  if (String(col('published', i)) > HOY) continue;
  const rs = String(col('rutas', i) || '').split(' ').filter(Boolean).map(x => routeOf(+x));
  books.set('isbn-' + idx.columns.isbn[i], { title: idx.columns.title[i], group: col('group', i), cats: col('categories', i), rs, grandes: new Set(rs.flatMap(r => r.grande)) });
}
const INF = 'infantil-y-juvenil';
const out = [];
const log = s => { console.log(s); out.push(s); };
let fails = 0;
const ok = (c, m) => { if (!c) fails++; log((c ? 'OK  ' : 'MAL ') + m); };

// Comprobaciones de datos (todas las facetas): nombres viejos, valores sin libros.
for (const k of ['grande', 'tipo', 'gen']) {
  const usados = new Map();
  for (const b of books.values()) for (const s of new Set(b.rs.flatMap(r => r[k]))) usados.set(s, (usados.get(s) || 0) + 1);
  const vacios = R.names[k].filter(n => !usados.get(n[0])).map(n => n[1]);
  const viejos = R.names[k].filter(n => !valid.has(n[1])).map(n => n[1]);
  const dif = R.names[k].filter(n => n[2] !== undefined && n[2] !== usados.get(n[0])).map(n => `${n[1]} ${n[2]}≠${usados.get(n[0]) || 0}`);
  log(`datos ${k}: ${R.names[k].length} valores; vacíos ${vacios.length} [${vacios.slice(0, 8)}]; fuera de la taxonomía ${viejos.length} [${viejos.slice(0, 8)}]; recuento≠índice ${dif.length} [${dif.slice(0, 5)}]`);
}

async function run(mobile) {
  const vp = mobile ? 'móvil 390' : 'escritorio';
  const browser = await chromium.launch();
  try {
    const ctx = await browser.newContext(mobile ? { serviceWorkers: 'block', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 } : { serviceWorkers: 'block', viewport: { width: 1366, height: 900 } });
    await ctx.addInitScript(() => { try { sessionStorage.setItem('dp-guia-web-v1', JSON.stringify({ ahora: 'no' })); } catch {} });
    const errs = [];
    const abrir = async hash => {
      const page = await ctx.newPage(); page.on('pageerror', e => errs.push(e.message));
      await page.goto(ORIGIN + '/recomendaciones/' + hash, { waitUntil: 'load', timeout: 90000 });
      await catalogoListo(page, { timeout: 90000 }); return page;
    };
    let page = await abrir('');
    const boxes = await page.evaluate(() => [...document.querySelectorAll('input[data-facet-for="grande"][data-show-only]')].map(i => ({ v: i.value, name: i.closest('label').textContent.trim(), sib: i.dataset.routeSiblings || '', visible: i.closest('label').offsetParent !== null })));
    await page.close();
    log(`[${vp}] casillas de primer nivel: ${boxes.map(b => b.name + (b.visible ? '' : '(oculta)')).join(', ')}`);
    const todos = [...boxes.map(b => ({ ...b, click: true })), ...boxes.flatMap(b => b.sib.split(' ').filter(Boolean)).map(v => ({ v, name: R.names.grande.find(n => n[0] === v)[1], click: false }))];
    for (const b of todos) {
      page = await abrir(b.click ? '' : '#grande=' + b.v);
      if (b.click) {
        await page.locator(`label:has(> input[data-show-only][value="${b.v}"])`).first().click();
        await page.waitForFunction(v => document.querySelector(`input[data-show-only][value="${v}"]`)?.checked, b.v, { timeout: 15000 }).catch(() => {});
        await catalogoListo(page).catch(() => {});
      }
      const esperado = [...books.values()].filter(x => x.grandes.has(b.v)).length;
      const s = await page.evaluate(() => ({
        hash: location.hash, count: document.querySelector('[data-catalogue-count]')?.textContent.trim() || '',
        ids: [...document.querySelectorAll('li.catalogue-card')].filter(c => !c.hidden && c.offsetParent !== null).map(c => c.dataset.bookId),
        tipo: [...document.querySelectorAll('[data-facet-group="tipo"] input[data-facet]')].filter(i => !i.closest('label').hidden).map(i => [i.value, i.closest('label').querySelector('span')?.textContent.replace(/\s*\(?[\d.]+\)?\s*$/, '').trim(), Number((i.closest('label').querySelector('[data-facet-count]')?.textContent || '').replace(/\D/g, '') || -1)]),
      }));
      const anunciado = Number((s.count.match(/[\d.]+/) || ['0'])[0].replace(/\./g, ''));
      ok(anunciado > 0 && s.ids.length > 0, `[${vp}] ${b.name} (${s.hash}): devuelve libros (${s.count}, ${s.ids.length} fichas pintadas)`);
      ok(anunciado === esperado, `[${vp}] ${b.name}: anuncia ${anunciado}, el índice tiene ${esperado}`);
      // «Género» dentro de esta categoría: recuento de cada casilla = libros con una ruta de grande=v y tipo=t.
      const malT = [], ceroT = [], viejoT = [];
      for (const [t, name, n] of s.tipo) {
        const e = [...books.values()].filter(x => x.rs.some(r => r.grande.includes(b.v) && r.tipo.includes(t))).length;
        if (n === 0 || e === 0) ceroT.push(name);
        if (n !== e) malT.push(`${name} ${n}≠${e}`);
        if (!valid.has(name)) viejoT.push(name);
      }
      ok(!malT.length && !ceroT.length && !viejoT.length, `[${vp}] ${b.name}: ${s.tipo.length} géneros con recuento correcto${malT.length ? ' — distintos: ' + malT.slice(0, 5) : ''}${ceroT.length ? ' — vacíos: ' + ceroT.slice(0, 5) : ''}${viejoT.length ? ' — nombres fuera de la taxonomía: ' + viejoT.slice(0, 5) : ''}`);
      const muestra = s.ids.slice(0, 30).map(id => [id, books.get(id)]);
      const fuera = muestra.filter(([, x]) => !x || !x.grandes.has(b.v)).map(([id]) => id);
      ok(fuera.length === 0, `[${vp}] ${b.name}: ${muestra.length} fichas de muestra son de esa categoría${fuera.length ? ' — no: ' + fuera.slice(0, 5) : ''}`);
      if (b.v === INF) {
        const adultos = muestra.filter(([, x]) => x && !/infantil|juvenil/.test(x.group + ' ' + x.cats)).map(([id, x]) => `${id} «${x.title.slice(0, 35)}» (${x.group})`);
        log(`     muestra de infantil con grupo antiguo de adultos: ${adultos.length} ${adultos.slice(0, 6).join('; ')}`);
      } else {
        const ninos = muestra.filter(([, x]) => x && (x.grandes.has(INF) || /infantil|juvenil/.test(x.group))).map(([id, x]) => `${id} «${x.title.slice(0, 35)}» (${x.group}; ${[...x.grandes]})`);
        log(`     muestra de ${b.name} con marca infantil/juvenil: ${ninos.length} ${ninos.slice(0, 6).join('; ')}`);
      }
      await page.close();
    }
    ok(errs.length === 0, `[${vp}] sin errores de página ${errs.slice(0, 2)}`);
  } finally { await browser.close(); }
}
try { await run(false); await run(true); } finally {
  fs.writeFileSync('.local/qa/filtros.txt', out.join('\n'));
  log(`fallos: ${fails}`);
}
