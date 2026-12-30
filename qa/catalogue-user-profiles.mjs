// Perfiles de usuario sobre el catálogo (20/12): recorridos humanos con ratón y dedo, en escritorio y móvil.
// Comprueba que lo que anuncia cada casilla es lo que sale, que desmarcar vuelve al principio, que las casillas
// «Solo mostrar» de arriba se suman y van a la par con «Tipo de libro», que el botón Kindle/Audiolibros da lo mismo
// que la casilla de formato y que recargar conserva la vista.
// Desde las categorías de Amazon (#2728) el «Tipo de libro» y el «Género» antiguos (grupo, genero) y la «grande» de «Solo
// mostrar» quedan fuera de escena (data-facet-offstage hidden): el lector usa «Género» (tipo) y «Subgénero» (gen), y un
// filtro fuera de escena (el de una página de género) se quita con su etiqueta de filtros activos.
// Uso: QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-user-profiles.mjs [--only=estable|tipo|solo|perfiles|botones|otros]
//      [--dispositivo=escritorio|movil]
// 26/12: «perfiles» y «botones» tardaban 850 y 795 s cada una (runs 51761305140 y 51920769544), el suelo del paso;
// --dispositivo parte cada sección en sus dos mitades (mismas comprobaciones) para repartirlas en jobs distintos, y
// cada cabecera lleva los segundos transcurridos y cada espera del catálogo que vence se anota, para ver dónde se va.
import { mostrarFlotantes } from './lib/flotantes.mjs';
import { chromium } from 'playwright';
import { catalogoListo, casillaAplicada, despertarCatalogo } from './lib/catalogo-listo.mjs';
const ORIGIN = (process.env.QA_ORIGIN || 'http://127.0.0.1:4173').replace(/\/$/, '');
const CHANNEL = process.env.QA_BROWSER_CHANNEL || undefined;
const ONLY = (process.argv.find(a => a.startsWith('--only=')) || '').slice(7);
const DISPOSITIVO = (process.argv.find(a => a.startsWith('--dispositivo=')) || '').slice(14);
if (DISPOSITIVO && !['escritorio', 'movil'].includes(DISPOSITIVO)) throw new Error(`--dispositivo=${DISPOSITIVO}: escritorio o movil`);
const T0 = Date.now();
const seg = () => Math.round((Date.now() - T0) / 1000);
const PAGES = ['/recomendaciones/', '/recomendaciones/kindle/', '/recomendaciones/audiolibros/', '/recomendaciones/peliculas/', '/recomendaciones/musica/'];
let fails = 0;
const ok = (cond, msg, extra = '') => { if (!cond) fails++; console.log((cond ? '  OK  ' : '  MAL ') + msg + (extra ? '  ' + extra : '')); };
const num = t => Number(String(t || '').replace(/[^\d]/g, '')) || 0;
const TYPE = 'tipo', GENRE = 'gen';

async function open(mobile, url, { listo = true } = {}) {
  const browser = await chromium.launch(CHANNEL ? { channel: CHANNEL } : {});
  const ctx = await browser.newContext(mobile ? { serviceWorkers: 'block', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 } : { serviceWorkers: 'block', viewport: { width: 1366, height: 900 } });
  await ctx.addInitScript(() => { try { sessionStorage.setItem('dp-guia-web-v1', JSON.stringify({ahora: 'no'})); } catch {} });
  const page = await ctx.newPage();
  page.errors = []; page.on('pageerror', e => page.errors.push(e.message));
  await page.goto(ORIGIN + url, { waitUntil: 'load' });
  await page.waitForTimeout(1200);
  // st0 de «estable» se lee antes de `ready` a propósito (HTML estático frente a vista cargada): ahí no se espera.
  if (listo) await despertarCatalogo(page);
  return { browser, page };
}
const tap = async (page, loc) => {
  await loc.scrollIntoViewIfNeeded(); await page.waitForTimeout(120);
  const b = await loc.boundingBox(); if (!b) throw new Error('sin caja');
  await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2, { delay: 90 });
  await page.waitForTimeout(700);
};
// Catálogo quieto (qa/lib/catalogo-listo.mjs): antes no miraba data-facets-pending ni data-catalogue-painting.
// Si vence (60 s por espera) no lanza, como antes: el assert dirá qué ve. Solo se anota cuánto se perdió.
const ready = page => {
  const t = Date.now();
  return catalogoListo(page).catch(e => console.log(`  (espera del catálogo vencida tras ${Math.round((Date.now() - t) / 1000)} s: ${String(e.message || e).split('\n')[0]})`))
    .then(() => page.waitForTimeout(300));
};
const snap = page => page.evaluate(([TYPE, GENRE]) => {
  const facet = k => [...document.querySelectorAll(`[data-facet-group="${k}"] input[data-facet]`)].filter(i => !i.closest('label').hidden).map(i => i.value + (i.checked ? '*' : '') + ':' + (i.closest('label').querySelector('[data-facet-count]')?.textContent || ''));
  const cards = [...document.querySelectorAll('li.catalogue-card')].filter(c => !c.hidden && c.offsetParent !== null);
  return {
    count: document.querySelector('[data-catalogue-count]')?.textContent.trim(), hash: location.hash, path: location.pathname,
    grupo: facet(TYPE), genero: facet(GENRE), formato: facet('formato'),
    ids: cards.slice(0, 12).map(c => c.dataset.bookId).join(','),
    checked: [...document.querySelectorAll('input[data-facet]:checked')].map(i => i.dataset.facet + '=' + i.value).sort((a, b) => a.localeCompare(b)).join(' '),
    enabledZero: [...document.querySelectorAll('input[data-facet]')].filter(i => !i.disabled && !i.checked && !i.closest('label').hidden && !i.closest('[data-facet-offstage]') && /\(0\)/.test(i.closest('label').textContent)).map(i => i.value),
  };
}, [TYPE, GENRE]);
const panel = async (page, mobile, on) => {
  if (!mobile) return;
  const sheet = page.locator('[data-catalogue-refine]').first();
  const shown = await sheet.count() && await sheet.isVisible().catch(() => false);
  if (on && !shown) { const t = page.locator('[data-catalogue-refine-toggle]').first(); if (await t.count()) { await mostrarFlotantes(page); await tap(page, t); } }
  if (!on && shown) { const v = page.locator('[data-catalogue-refine] button:has-text("Ver")').first(); if (await v.count() && await v.isVisible()) await tap(page, v); }
};
async function box(page, mobile, k, value) {
  const g = page.locator(`details[data-facet-group="${k}"]`).first();
  if (await g.evaluate(d => d.hidden || d.hasAttribute('data-facet-offstage'))) {
    // Fuera de escena no hay casilla: si está marcada (página de género), el lector la quita con su etiqueta activa.
    const input = g.locator(`input[value="${value}"]`).first();
    if (!(await input.count()) || !(await input.isChecked())) return null;
    const name = (await g.locator(`label:has(input[value="${value}"]) span`).first().textContent()).trim();
    await tap(page, page.locator(`button.catalogue-chip[aria-label="Quitar el filtro ${name}"]`).first());
    await ready(page);
    return 0;
  }
  await panel(page, mobile, true);
  if (!(await g.evaluate(d => d.open))) await tap(page, g.locator('summary'));
  await ready(page);
  const label = g.locator(`label:has(input[value="${value}"])`).first();
  if (!(await label.isVisible())) { const more = g.locator('[data-facet-more]'); if (await more.count() && await more.isVisible()) await tap(page, more); }
  if (!(await label.isVisible())) { await panel(page, mobile, false); return null; }
  const badge = num(await label.locator('[data-facet-count]').textContent());
  const was = await label.locator('input').isChecked();
  // Se espera a la casilla aplicada y al catálogo quieto: a los 500 ms el recuento aún era el de antes (run 51497758538).
  const t = Date.now();
  await tap(page, label); await casillaAplicada(page, k, value, !was);
  const s = Math.round((Date.now() - t) / 1000);
  if (s >= 10) console.log(`  (la casilla ${k}=${value} tardó ${s} s en quedar aplicada)`);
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
  if (DISPOSITIVO && DISPOSITIVO !== (mobile ? 'movil' : 'escritorio')) continue;
  const tagv = mobile ? '[móvil]' : '[escritorio]';
  for (const p of PAGES) {
    if (ONLY && ONLY !== 'estable') break;
    // 1) Sin cambios al cargar: el HTML y la vista cargada dicen lo mismo.
    const { browser, page } = await open(mobile, p, { listo: false });
    const st0 = await snap(page);
    await panel(page, mobile, true);
    await tap(page, page.locator(`details[data-facet-group="${GENRE}"] > summary`).first());
    const st1 = await snap(page); await ready(page); const st2 = await snap(page);
    console.log(`\n${tagv} ${p}  estático ${st0.count} · cargado ${st2.count}`);
    ok(st0.count === st2.count, 'recuento igual antes y después de cargar', `${st0.count} → ${st2.count}`);
    // Las casillas de tipo y género nacen con el primer toque: lo que se ve al abrir el grupo es lo que queda al cargar.
    ok(st1.genero.length > 0 && st1.genero.join() === st2.genero.join(), 'lista de géneros no cambia al cargar', st1.genero.slice(0, 4).join(' ') + ' → ' + st2.genero.slice(0, 4).join(' '));
    ok(st1.grupo.length > 0 && st1.grupo.join() === st2.grupo.join(), 'tipo de libro no cambia al cargar');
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
    // Los ocho tipos con más libros (salen del propio catálogo, sin lista fija).
    const top = (await snap(page)).grupo.map(x => x.split(':')).sort((a, b) => num(b[1]) - num(a[1])).slice(0, 8).map(([v]) => v.replace(/\*$/, ''));
    ok(top.length >= 5, 'hay tipos de libro con recuento', top.join(' '));
    for (const g of top) {
      const badge = await box(page, mobile, TYPE, g); const a = await snap(page);
      ok(badge === num(a.count), `${g}: la casilla anuncia ${badge} y salen ${a.count}`);
      await box(page, mobile, TYPE, g); const b = await snap(page);
      ok(b.count === base && !b.checked, `${g}: al desmarcar vuelve a ${base}`, `${b.count} [${b.checked}]`);
    }
    await browser.close();
  }

  if (!ONLY || ONLY === 'solo') {
    // 2b) «Solo mostrar»: todo sale por defecto. Desde la cascada (#2701) la fila es la raíz de las categorías de Amazon
    // (data-facet-for="grande"): elegir un grupo deja solo ese (ya no se suman), la fila se esconde y la cascada enseña el
    // camino y lo que cuelga; cada hijo anuncia lo que sale y quitar la raíz vuelve a la vista entera. Nada se recuerda
    // al volver sin hash.
    const { browser, page } = await open(mobile, '/recomendaciones/');
    const base = (await snap(page)).count;
    console.log(`\n${tagv} Solo mostrar: raíz de la cascada (base ${base})`);
    const only = value => tap(page, page.locator(`label.catalogue-show-only__item:has(input[value="${value}"])`).first()).then(() => ready(page)).then(() => snap(page));
    const comic = 'comic-y-manga';
    const a = await only(comic);
    ok(a.checked === `grande=${comic}`, 'cómic marca su grupo', a.checked);
    ok(num(a.count) > 0 && num(a.count) < num(base), 'el grupo acota el catálogo', `${base} → ${a.count}`);
    const kid = page.locator('.catalogue-cascade__kid').first();
    ok(await kid.count() > 0, 'la cascada ofrece lo que cuelga de cómic');
    if (await kid.count()) {
      const promised = num(await kid.locator('small').textContent());
      await tap(page, kid); await ready(page); const k = await snap(page);
      ok(num(k.count) === promised, 'el hijo de la cascada anuncia lo que sale', `${promised} → ${k.count} [${k.checked}]`);
    }
    await tap(page, page.locator('.catalogue-cascade__chip').first()); await ready(page); const d = await snap(page);
    ok(d.count === base && !d.checked, 'quitar la raíz vuelve a todo', `${d.count} [${d.checked}]`);
    await only('novela');
    await page.goto(ORIGIN + '/recomendaciones/'); await page.waitForTimeout(800); const e = await snap(page);
    ok(e.count === base && !e.checked, 'volver sin hash no recuerda nada', `${e.count} [${e.checked}]`);
    ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
    await browser.close();
  }

  if (!ONLY || ONLY === 'perfiles') {
    const perfiles = [
      ['Lectora de romántica en Kindle', [[TYPE, 'romantica-y-erotica'], ['formato', 'ebook']]],
      ['Thriller en audiolibro', [['formato', 'audiolibro'], [TYPE, 'misterio-y-thriller']]],
      // Infantil: la edad con más libros de las que ofrece la página (los valores edad-* cambian con las categorías de Amazon).
      ['Padre buscando infantil en tapa dura', [[TYPE, st => st.grupo.map(x => x.split(':')).filter(([v]) => /^edad-(?!juvenil)/.test(v)).sort((a, b) => num(b[1]) - num(a[1]))[0]?.[0]?.replace(/[*]$/, '') || 'sin-edad-infantil'], ['formato', 'tapa-dura']]],
      ['Novela histórica en tapa blanda', [[TYPE, 'historica'], ['formato', 'tapa-blanda']]],
      ['Cómic', [[GENRE, 'comic-y-novela-grafica']]],
      ['Terror y fantasía (dos géneros)', [[TYPE, 'terror'], [TYPE, 'fantasia']]],
    ];
    for (const [name, steps] of perfiles) {
      const { browser, page } = await open(mobile, '/recomendaciones/');
      const base = (await snap(page)).count, base0 = base;
      console.log(`\n${tagv} Perfil: ${name}  [t=${seg()} s]`);
      const used = new Set(); let prev = num(base);
      for (const [k, want] of steps) {
        const v = typeof want === 'function' ? want(await snap(page)) : want;
        const badge = await box(page, mobile, k, v); const a = await snap(page);
        if (badge === null) { ok(false, `${k}=${v}: casilla no visible`); continue; }
        if (!used.has(k)) ok(badge === num(a.count), `${k}=${v}: anuncia ${badge}, salen ${a.count}`);
        else ok(num(a.count) >= prev, `${k}=${v}: segundo valor del mismo grupo suma (o)`, `${prev} → ${a.count}`);
        ok(!a.enabledZero.length, '  sin casillas activas a (0)', a.enabledZero.join(' '));
        used.add(k); prev = num(a.count);
      }
      await reloadSame(page, name);
      const clear = page.locator('[data-catalogue-clear]').first();
      if (await clear.isVisible()) { await tap(page, clear); await ready(page); }
      else {
        // Solo categorías de Amazon (y como mucho el formato de la vista): renderActive no repite su chip abajo ni pinta
        // «Eliminar filtros»; el camino se quita en la cascada de arriba y la vista Kindle/Audiolibros, con su botón.
        const rootChip = page.locator('.catalogue-cascade__chip').first();
        ok(await rootChip.isVisible(), 'sin «Eliminar filtros», la cascada enseña el camino para quitarlo');
        if (await rootChip.isVisible()) { await tap(page, rootChip); await ready(page); }
        const view = page.locator('[data-format-view][aria-pressed="true"]').first();
        if (await view.count() && await view.isVisible()) { await tap(page, view); await ready(page); }
      }
      const c = await snap(page);
      ok(c.count === base0 && !c.checked && !/kindle|audiolibros|peliculas|musica/.test(new URL(page.url()).pathname), 'Eliminar filtros vuelve al catálogo entero', `${c.count} [${c.checked}] ${new URL(page.url()).pathname}`);
      ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
      await browser.close();
    }
  }

  if (!ONLY || ONLY === 'botones') {
    // 3) Botón de vista (Kindle, Audiolibros, Películas, Música) = casilla, y combinado con género da lo mismo por los dos caminos.
    for (const [faceta, f, btn] of [['formato', 'ebook', 'ebook'], ['formato', 'audiolibro', 'audiolibro'], ['pantalla', 'en-prime-video', 'pantalla:en-prime-video'], ['pantalla', 'con-banda-sonora', 'pantalla:con-banda-sonora']]) {
      let { browser, page } = await open(mobile, '/recomendaciones/');
      await box(page, mobile, faceta, f); await box(page, mobile, TYPE, 'misterio-y-thriller'); const a = await snap(page); await browser.close();
      ({ browser, page } = await open(mobile, '/recomendaciones/'));
      await tap(page, page.locator(`[data-format-view="${btn}"]`).first()); await ready(page);
      await box(page, mobile, TYPE, 'misterio-y-thriller'); const b = await snap(page);
      console.log(`\n${tagv} ${f} + thriller: casilla ${a.count} / botón ${b.count} (${b.path})  [t=${seg()} s]`);
      ok(a.count === b.count, `${f}+thriller: mismo recuento por casilla y por botón`);
      ok(a.ids === b.ids, `${f}+thriller: mismas tarjetas`);
      await tap(page, page.locator(`[data-format-view="${btn}"]`).first()); await ready(page);
      const c = await snap(page); ok(!c.checked.includes(faceta + '='), `${f}: volver a pulsar el botón quita la vista`, `${c.path} [${c.checked}]`);
      await box(page, mobile, TYPE, 'misterio-y-thriller'); const d = await snap(page);
      ok(!d.checked, 'quitar el género deja el catálogo sin filtros', `${d.count} [${d.checked}]`);
      await browser.close();
    }
  }

  if (!ONLY || ONLY === 'generos') {
    // 3b) Las páginas de género propias se retiraron (24/12). Lo que queda de ellas tiene que servir: el enlace antiguo
    // #genero=… sigue filtrando sin salir del catálogo, y la página de su categoría lleva al catálogo con ella marcada.
    const muestra = mobile ? [['misterio-y-thriller', 'misterio-y-thriller'], ['romantasy', 'fantasia']]
      : [['fantasia', 'fantasia'], ['ciencia-ficcion', 'ciencia-ficcion'], ['terror', 'terror']];
    for (const [g, tipo] of muestra) {
      let { browser, page } = await open(mobile, `/recomendaciones/#genero=${g}`);
      await ready(page); const a = await snap(page);
      console.log(`\n${tagv} Enlace antiguo #genero=${g}: ${a.count} (${a.path})`);
      ok(num(a.count) > 0 && a.checked === 'genero=' + g && a.path === '/recomendaciones/', `${g}: el enlace antiguo filtra en el catálogo`, `${a.path} ${a.count} [${a.checked}]`);
      await reloadSame(page, `#genero=${g}`);
      ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
      await browser.close();
      ({ browser, page } = await open(mobile, `/recomendaciones/categorias/novela/${tipo}/`));
      const link = page.locator('.genre-actions a[href^="/recomendaciones/#"]').first();
      const total = Number(((await link.textContent()) || '').replace(/\D/g, ''));
      await tap(page, link); await page.waitForURL(u => u.pathname === '/recomendaciones/');
      await ready(page); const b = await snap(page);
      ok(b.checked.includes('tipo=' + tipo) && total > 0 && num(b.count) === total, `${tipo}: su página lleva al catálogo con la categoría marcada y los libros que anuncia`, `${b.path} ${b.count} de ${total} [${b.checked}]`);
      ok(!page.errors.length, 'sin errores JS', page.errors.join(' | '));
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
    // La búsqueda llega al hash con un poco de retraso: recargar antes la perdería y no es lo que mide esta prueba.
    await page.waitForFunction(() => /(^#|&)q=/.test(location.hash), null, { timeout: 10000 }).catch(() => {});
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
console.log(`\nFALLOS: ${fails}  [t=${seg()} s]`);
process.exit(fails ? 1 : 0);
