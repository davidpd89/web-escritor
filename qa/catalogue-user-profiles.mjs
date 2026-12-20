// Perfiles de usuario sobre el catálogo (20/12): recorridos humanos con ratón y dedo, en escritorio y móvil.
// Comprueba que lo que anuncia cada casilla es lo que sale, que desmarcar vuelve al principio, que las secciones aparte
// (manuales, religión, infantil, juvenil, cómic) se recuerdan y se olvidan con «Eliminar filtros», que el botón
// Kindle/Audiolibros da lo mismo que la casilla de formato y que recargar conserva la vista.
// Uso: QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-user-profiles.mjs [--only=estable|tipo|aparte|perfiles|botones|otros]
import { chromium } from 'playwright';
const ORIGIN = (process.env.QA_ORIGIN || 'http://127.0.0.1:4173').replace(/\/$/, '');
const CHANNEL = process.env.QA_BROWSER_CHANNEL || undefined;
const ONLY = (process.argv.find(a => a.startsWith('--only=')) || '').slice(7);
const PAGES = ['/recomendaciones/', '/recomendaciones/kindle/', '/recomendaciones/audiolibros/', '/recomendaciones/generos/fantasia/'];
let fails = 0;
const ok = (cond, msg, extra = '') => { if (!cond) fails++; console.log((cond ? '  OK  ' : '  MAL ') + msg + (extra ? '  ' + extra : '')); };
const num = t => Number(String(t || '').replace(/[^\d]/g, '')) || 0;

async function open(mobile, url) {
  const browser = await chromium.launch(CHANNEL ? { channel: CHANNEL } : {});
  const ctx = await browser.newContext(mobile ? { serviceWorkers: 'block', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 } : { serviceWorkers: 'block', viewport: { width: 1366, height: 900 } });
  await ctx.addInitScript(() => { try { sessionStorage.setItem('dp-guia-web-v1', JSON.stringify({ahora: 'no'})); } catch {} });
  const page = await ctx.newPage();
  page.errors = []; page.on('pageerror', e => page.errors.push(e.message));
  await page.goto(ORIGIN + url, { waitUntil: 'load' });
  await page.waitForTimeout(1200);
  return { browser, page };
}
const tap = async (page, loc) => {
  await loc.scrollIntoViewIfNeeded(); await page.waitForTimeout(120);
  const b = await loc.boundingBox(); if (!b) throw new Error('sin caja');
  await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2, { delay: 90 });
  await page.waitForTimeout(700);
};
const ready = page => page.waitForFunction(() => document.querySelector('[data-catalogue-ready="true"]') && !document.querySelector('.catalogue-is-loading'), null, { timeout: 60000 }).catch(() => {}).then(() => page.waitForTimeout(800));
const snap = page => page.evaluate(() => {
  const facet = k => [...document.querySelectorAll(`[data-facet-group="${k}"] input[data-facet]`)].filter(i => !i.closest('label').hidden).map(i => i.value + (i.checked ? '*' : '') + ':' + (i.closest('label').querySelector('[data-facet-count]')?.textContent || ''));
  const cards = [...document.querySelectorAll('li.catalogue-card')].filter(c => !c.hidden && c.offsetParent !== null);
  return {
    count: document.querySelector('[data-catalogue-count]')?.textContent.trim(), hash: location.hash, path: location.pathname,
    grupo: facet('grupo'), genero: facet('genero'), formato: facet('formato'),
    ids: cards.slice(0, 12).map(c => c.dataset.bookId).join(','),
    checked: [...document.querySelectorAll('input[data-facet]:checked')].map(i => i.dataset.facet + '=' + i.value).sort((a, b) => a.localeCompare(b)).join(' '),
    enabledZero: [...document.querySelectorAll('input[data-facet]')].filter(i => !i.disabled && !i.checked && !i.closest('label').hidden && /\(0\)/.test(i.closest('label').textContent)).map(i => i.value),
  };
});
const panel = async (page, mobile, on) => {
  if (!mobile) return;
  const sheet = page.locator('[data-catalogue-refine]').first();
  const shown = await sheet.count() && await sheet.isVisible().catch(() => false);
  if (on && !shown) { const t = page.locator('[data-catalogue-refine-toggle]').first(); if (await t.count()) await tap(page, t); }
  if (!on && shown) { const v = page.locator('[data-catalogue-refine] button:has-text("Ver")').first(); if (await v.count() && await v.isVisible()) await tap(page, v); }
};
async function box(page, mobile, k, value) {
  await panel(page, mobile, true);
  const g = page.locator(`details[data-facet-group="${k}"]`).first();
  if (!(await g.evaluate(d => d.open))) await tap(page, g.locator('summary'));
  await ready(page);
  const label = g.locator(`label:has(input[value="${value}"])`).first();
  if (!(await label.isVisible())) { const more = g.locator('[data-facet-more]'); if (await more.count() && await more.isVisible()) await tap(page, more); }
  if (!(await label.isVisible())) { await panel(page, mobile, false); return null; }
  const badge = num(await label.locator('[data-facet-count]').textContent());
  await tap(page, label); await page.waitForTimeout(500);
  await panel(page, mobile, false);
  return badge;
}
const reloadSame = async (page, label) => {
  const a = await snap(page);
  await page.reload({ waitUntil: 'load' }); await page.waitForTimeout(800);
  if (a.hash) await ready(page);
  const b = await snap(page);
  ok(a.count === b.count && a.checked === b.checked, label + ': recargar conserva recuento y casillas', `${a.count} [${a.checked}] → ${b.count} [${b.checked}]`);
};

for (const mobile of [false, true]) {
  const tagv = mobile ? '[móvil]' : '[escritorio]';
  for (const p of PAGES) {
    if (ONLY && ONLY !== 'estable') break;
    // 1) Sin cambios al cargar: el HTML y la vista cargada dicen lo mismo.
    const { browser, page } = await open(mobile, p);
    const st0 = await snap(page);
    await panel(page, mobile, true);
    await tap(page, page.locator('details[data-facet-group="genero"] > summary').first());
    const st1 = await snap(page); await ready(page); const st2 = await snap(page);
    console.log(`\n${tagv} ${p}  estático ${st0.count} · cargado ${st2.count}`);
    ok(st0.count === st2.count, 'recuento igual antes y después de cargar', `${st0.count} → ${st2.count}`);
    ok(st0.genero.join() === st2.genero.join(), 'lista de géneros no cambia al cargar', st0.genero.slice(0, 4).join(' ') + ' → ' + st2.genero.slice(0, 4).join(' '));
    ok(st0.grupo.join() === st2.grupo.join(), 'tipo de libro no cambia al cargar');
    ok(st0.formato.join() === st2.formato.join(), 'formato no cambia al cargar', st0.formato.join(' ') + ' → ' + st2.formato.join(' '));
    ok(st0.ids === st2.ids, 'las primeras tarjetas no cambian al cargar');
    ok(!st2.enabledZero.length, 'ninguna casilla activa con (0)', st2.enabledZero.join(' '));
    ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
    await browser.close();
  }

  if (!ONLY || ONLY === 'tipo') {
    // 2) Cada «Tipo de libro»: lo que anuncia la casilla es lo que sale; desmarcar vuelve al principio.
    const { browser, page } = await open(mobile, '/recomendaciones/');
    const base = (await snap(page)).count;
    console.log(`\n${tagv} Tipo de libro: marcar y desmarcar (base ${base})`);
    for (const g of ['novela', 'poesia', 'ensayo', 'historia', 'crecimiento', 'cocina', 'viajes', 'comic', 'infantil', 'juvenil', 'religion', 'manuales']) {
      const badge = await box(page, mobile, 'grupo', g); const a = await snap(page);
      ok(badge === num(a.count), `${g}: la casilla anuncia ${badge} y salen ${a.count}`);
      await box(page, mobile, 'grupo', g); const b = await snap(page);
      ok(b.count === base && !b.checked, `${g}: al desmarcar vuelve a ${base}`, `${b.count} [${b.checked}]`);
    }
    await browser.close();
  }

  if (!ONLY || ONLY === 'aparte') {
    // 2b) Secciones aparte: marcar una enseña solo esa, se recuerda al volver sin hash y «Eliminar todos» la olvida.
    const { browser, page } = await open(mobile, '/recomendaciones/');
    const base = (await snap(page)).count;
    console.log(`\n${tagv} Secciones aparte: recordar y olvidar (base ${base})`);
    const badge = await box(page, mobile, 'grupo', 'comic'); const a = await snap(page);
    ok(badge === num(a.count), `comic: anuncia ${badge}, salen ${a.count}`);
    await page.goto(ORIGIN + '/recomendaciones/'); await ready(page); const b = await snap(page);
    ok(b.count === a.count && /grupo=comic/.test(b.checked), 'volver sin hash recuerda cómic', `${b.count} [${b.checked}]`);
    const clear = page.locator('[data-catalogue-clear]').first();
    if (await clear.isVisible()) { await tap(page, clear); const c = await snap(page); ok(c.count === base && !c.checked, 'Eliminar todos vuelve a la vista general', `${c.count} [${c.checked}]`); }
    else ok(false, 'botón «Eliminar filtros» no visible');
    await page.goto(ORIGIN + '/recomendaciones/'); await ready(page); const d = await snap(page);
    ok(d.count === base && !d.checked, 'tras eliminar, volver ya no recuerda cómic', `${d.count} [${d.checked}]`);
    await box(page, mobile, 'grupo', 'infantil'); await box(page, mobile, 'grupo', 'infantil');
    await page.goto(ORIGIN + '/recomendaciones/'); await ready(page); const e = await snap(page);
    ok(e.count === base && !e.checked, 'desmarcar infantil tampoco se recuerda', `${e.count} [${e.checked}]`);
    ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
    await browser.close();
  }

  if (!ONLY || ONLY === 'perfiles') {
    const perfiles = [
      ['Lectora de romantasy en Kindle', [['grupo', 'novela'], ['genero', 'romantasy'], ['formato', 'ebook']]],
      ['Thriller en audiolibro', [['formato', 'audiolibro'], ['genero', 'misterio-y-thriller']]],
      ['Padre buscando infantil en tapa dura', [['grupo', 'infantil'], ['formato', 'tapa-dura']]],
      ['Novela histórica en tapa blanda', [['genero', 'novela-historica'], ['formato', 'tapa-blanda']]],
      ['Cómic', [['grupo', 'comic']]],
      ['Terror y fantasía (dos géneros)', [['genero', 'terror'], ['genero', 'fantasia']]],
    ];
    for (const [name, steps] of perfiles) {
      const { browser, page } = await open(mobile, '/recomendaciones/');
      const base = (await snap(page)).count, base0 = base;
      console.log(`\n${tagv} Perfil: ${name}`);
      const used = new Set(); let prev = num(base);
      for (const [k, v] of steps) {
        const badge = await box(page, mobile, k, v); const a = await snap(page);
        if (badge === null) { ok(false, `${k}=${v}: casilla no visible`); continue; }
        if (!used.has(k)) ok(badge === num(a.count), `${k}=${v}: anuncia ${badge}, salen ${a.count}`);
        else ok(num(a.count) >= prev, `${k}=${v}: segundo valor del mismo grupo suma (o)`, `${prev} → ${a.count}`);
        ok(!a.enabledZero.length, '  sin casillas activas a (0)', a.enabledZero.join(' '));
        used.add(k); prev = num(a.count);
      }
      await reloadSame(page, name);
      const clear = page.locator('[data-catalogue-clear]').first();
      if (await clear.isVisible()) { await tap(page, clear); await ready(page); const c = await snap(page); ok(c.count === base0 && !c.checked && !/kindle|audiolibros|generos/.test(new URL(page.url()).pathname), 'Eliminar filtros vuelve al catálogo entero', `${c.count} [${c.checked}] ${new URL(page.url()).pathname}`); }
      else ok(false, 'botón «Eliminar filtros» no visible');
      ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
      await browser.close();
    }
  }

  if (!ONLY || ONLY === 'botones') {
    // 3) Botón Kindle/Audiolibros = casilla, y combinado con género da lo mismo por los dos caminos.
    for (const [f, btn] of [['ebook', 'ebook'], ['audiolibro', 'audiolibro']]) {
      let { browser, page } = await open(mobile, '/recomendaciones/');
      await box(page, mobile, 'formato', f); await box(page, mobile, 'genero', 'misterio-y-thriller'); const a = await snap(page); await browser.close();
      ({ browser, page } = await open(mobile, '/recomendaciones/'));
      await tap(page, page.locator(`[data-format-view="${btn}"]`).first()); await ready(page);
      await box(page, mobile, 'genero', 'misterio-y-thriller'); const b = await snap(page);
      console.log(`\n${tagv} ${f} + thriller: casilla ${a.count} / botón ${b.count} (${b.path})`);
      ok(a.count === b.count, `${f}+thriller: mismo recuento por casilla y por botón`);
      ok(a.ids === b.ids, `${f}+thriller: mismas tarjetas`);
      await tap(page, page.locator(`[data-format-view="${btn}"]`).first()); await ready(page);
      const c = await snap(page); ok(!c.checked.includes('formato='), `${f}: volver a pulsar el botón quita el formato`, `${c.path} [${c.checked}]`);
      await box(page, mobile, 'genero', 'misterio-y-thriller'); const d = await snap(page);
      ok(!d.checked, 'quitar el género deja el catálogo sin filtros', `${d.count} [${d.checked}]`);
      await browser.close();
    }
  }

  if (!ONLY || ONLY === 'generos') {
    // 3b) Página de género = catálogo con ese género marcado: marcar solo ese género en el catálogo lleva a su URL con
    // el mismo recuento; lo editorial solo se ve en su ruta; desmarcarlo vuelve al catálogo entero.
    for (const g of ['fantasia', 'romantasy', 'terror', 'misterio-y-thriller', 'ciencia-ficcion']) {
      let { browser, page } = await open(mobile, `/recomendaciones/generos/${g}/`);
      await ready(page); const a = await snap(page);
      const extra = () => page.evaluate(() => { const e = document.querySelector('[data-route-extra]'); return e ? !e.hidden : null; });
      console.log(`\n${tagv} Género ${g}: página ${a.count} (${a.path})`);
      ok(a.checked === 'genero=' + g, `${g}: la página llega con el género marcado`, a.checked);
      ok(await extra() === true, `${g}: lo editorial se ve en su página`);
      await box(page, mobile, 'formato', 'ebook'); const k = await snap(page);
      ok(k.path === `/recomendaciones/generos/${g}/` && /formato=ebook/.test(k.hash), `${g}+Kindle: sigue en la página del género`, k.path + k.hash);
      await reloadSame(page, `${g}+Kindle`);
      await box(page, mobile, 'formato', 'ebook'); await box(page, mobile, 'genero', g); const c = await snap(page);
      ok(c.path === '/recomendaciones/' && !c.checked, `${g}: desmarcar el género vuelve al catálogo`, `${c.path} [${c.checked}]`);
      ok(await extra() !== true, `${g}: lo editorial no se ve fuera de su ruta`);
      ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
      await browser.close();
      ({ browser, page } = await open(mobile, '/recomendaciones/'));
      const badge = await box(page, mobile, 'genero', g); const b = await snap(page);
      ok(b.path === `/recomendaciones/generos/${g}/` && b.count === a.count && num(b.count) === badge, `${g}: marcarlo en el catálogo da su página con el mismo recuento`, `${b.path} ${b.count} / ${a.count} / ${badge}`);
      ok(b.ids === a.ids, `${g}: mismas primeras tarjetas por los dos caminos`);
      await browser.close();
    }
  }

  if (!ONLY || ONLY === 'otros') {
    const { browser, page } = await open(mobile, '/recomendaciones/');
    const base = (await snap(page)).count;
    console.log(`\n${tagv} Buscador, próximamente y orden (base ${base})`);
    // El autor sale del propio catálogo (sin libros fijos): el apellido de la primera tarjeta con autor legible.
    const who = await page.evaluate(() => [...document.querySelectorAll('li.catalogue-card')].map(c => c.querySelector('.catalogue-author')?.textContent.trim() || '').find(a => /^[\p{L} .'-]{4,}$/u.test(a)) || '');
    const surname = who.split(/\s+/).filter(w => w.length > 3).pop() || who;
    const q = page.locator('[data-filter="q"]').first();
    await q.scrollIntoViewIfNeeded(); await q.click(); await q.type(surname, { delay: 60 }); await page.keyboard.press('Enter'); await ready(page); await page.waitForTimeout(800);
    const s = await snap(page);
    const authors = await page.evaluate(() => [...document.querySelectorAll('li.catalogue-card')].filter(c => !c.hidden && c.offsetParent).slice(0, 8).map(c => c.querySelector('.catalogue-author')?.textContent.trim()));
    const fold = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    ok(num(s.count) > 0 && authors.some(a => fold(a).includes(fold(surname))), `buscar «${surname}» da libros suyos`, `${s.count} · ${authors.slice(0, 3).join(' | ')}`);
    await reloadSame(page, 'búsqueda');
    const q2 = page.locator('[data-filter="q"]').first(); await q2.fill(''); await page.keyboard.press('Enter'); await page.waitForTimeout(1200);
    ok((await snap(page)).count === base, 'vaciar la búsqueda vuelve al principio', (await snap(page)).count);
    const tog = page.locator('[data-catalogue-toggle]').first();
    await tap(page, tog); await ready(page); const t1 = await snap(page);
    ok(num(t1.count) > num(base), '«Incluir próximamente» suma los que no han salido', `${base} → ${t1.count}`);
    await tap(page, tog); const t2 = await snap(page);
    ok(t2.count === base, 'apagarlo vuelve al principio', t2.count);
    ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
    await browser.close();
  }
}
console.log(`\nFALLOS: ${fails}`);
process.exit(fails ? 1 : 0);
