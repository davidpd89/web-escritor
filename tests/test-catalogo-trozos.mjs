// Primer toque en las pestañas de /recomendaciones/ (23/12): el trabajo sobre las 26.000 tarjetas va a trozos que ceden el
// hilo (inSlices), las filas del índice pasan a tarjetas a trozos (cardsFromIndex) y sin texto buscado no se normaliza
// ninguna tarjeta (textMatch). Se prueban las funciones reales extraídas de assets/reading-catalogue.js.
// La paridad visible con la versión anterior la comprueba qa/primer-toque-paridad.mjs en el navegador.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8');
const line = name => { const m = new RegExp(`\\n  const ${name} = [^\\n]*`).exec(src); assert.ok(m, `no se encontró ${name}`); return m[0]; };
const block = name => { const m = new RegExp(`\\n  const ${name} = [\\s\\S]*?\\n  };`).exec(src); assert.ok(m, `no se encontró ${name}`); return m[0]; };
const cardClass = /\n {2}class Card \{[\s\S]*?\n {2}\}/.exec(src)?.[0];
assert.ok(cardClass, 'no se encontró class Card');

const slices = new Function(`${line('yieldTask')}\n${line('SLICE_MS')}\n${block('inSlices')}\nreturn {inSlices, SLICE_MS};`)();
const busy = ms => { const end = performance.now() + ms; while (performance.now() < end) { /* trabajo */ } };

test('inSlices recorre todo en orden, con su índice, y acaba en true', async () => {
  const seen = [];
  assert.equal(await slices.inSlices(['a', 'b', 'c'], (x, i) => seen.push([x, i])), true);
  assert.deepEqual(seen, [['a', 0], ['b', 1], ['c', 2]]);
  assert.equal(await slices.inSlices([], () => assert.fail('no hay nada que recorrer')), true);
});

test('inSlices cede el hilo entre trozos: un temporizador corre antes de acabar', async () => {
  const items = Array.from({length: 40}, (_, i) => i);
  let timerRan = false, ranBeforeEnd = false;
  setTimeout(() => { timerRan = true; }, 0);
  await slices.inSlices(items, i => { busy(5); if (i === items.length - 1) ranBeforeEnd = timerRan; });
  assert.ok(ranBeforeEnd, `40 × 5 ms en trozos de ${slices.SLICE_MS} ms deben dejar correr el temporizador antes del último`);
});

test('ningún trozo pasa mucho de SLICE_MS', async () => {
  const items = Array.from({length: 60}, (_, i) => i), gaps = [];
  let last = performance.now();
  const tick = setInterval(() => { const now = performance.now(); gaps.push(now - last); last = now; }, 0);
  await slices.inSlices(items, () => busy(3));
  clearInterval(tick);
  // El intervalo solo corre entre trozos: el hueco más largo es un trozo (35 ms + un elemento de 3 ms + margen del reloj).
  assert.ok(Math.max(...gaps) < slices.SLICE_MS + 40, `hueco máximo ${Math.round(Math.max(...gaps))} ms`);
});

test('inSlices se abandona entre trozos si el trabajo ya no vale (otra vista pedida)', async () => {
  const items = Array.from({length: 40}, (_, i) => i);
  let done = 0, stale = false;
  setTimeout(() => { stale = true; }, 0);
  assert.equal(await slices.inSlices(items, () => { busy(5); done++; }, () => stale), false);
  assert.ok(done < items.length, 'debe parar antes de recorrerlo todo');
});

test('cardsFromIndex a trozos da las mismas tarjetas y páginas que la conversión de una vez', async () => {
  const make = new Function(`${line('yieldTask')}\n${line('SLICE_MS')}\n${block('inSlices')}\n${line('camel')}\n${cardClass}\nconst lazyCards = new WeakMap();\n${block('cardsFromIndex')}\nreturn {cardsFromIndex, lazyCards};`)();
  const cols = ['book-id', 'title', 'no-cover', 'format-prices'];
  const rows = Array.from({length: 130}, (_, i) => [`b${i}`, `Título ${i}`, i % 7 ? '' : 1, i % 3 ? `ebook:${i}` : '']);
  const data = {cols, rows, page_size: 48};
  const cards = await make.cardsFromIndex(data);
  assert.equal(cards.length, 130 - 48);
  cards.forEach((card, k) => {
    const i = k + 48, want = {bookId: `b${i}`, title: `Título ${i}`};
    if (!(i % 7)) want.noCover = '';
    if (i % 3) want.formatPrices = `ebook:${i}`;
    assert.deepEqual(card.dataset, want);
    assert.deepEqual(make.lazyCards.get(card), {page: Math.floor(i / 48) + 1});
    assert.equal(card.memo, null);
  });
  const all = await make.cardsFromIndex(data, 0);
  assert.equal(all.length, 130);
  assert.deepEqual(make.lazyCards.get(all[0]), {page: 1});
});

test('sin texto buscado textMatch no normaliza ninguna tarjeta', () => {
  let calls = 0;
  const def = /\n {2}const textMatch = [\s\S]*?\);\n/.exec(src)?.[0];
  assert.ok(def, 'no se encontró textMatch');
  const textMatch = new Function('searchOf', 'compactOf', 'fuzzyTerm', 'queryOf', `let fuzzyQuery = null; ${def} return textMatch;`)(
    card => { calls++; return card.text; }, card => card.text.replace(/\W/g, ''), () => false, v => v.q.split(' ').map(t => [t, t]));
  const card = {text: 'cien anos de soledad'};
  assert.equal(textMatch(card, {q: ''}), true);
  assert.equal(calls, 0);
  assert.equal(textMatch(card, {q: 'soledad'}), true);
  assert.equal(textMatch(card, {q: 'quijote'}), false);
  assert.ok(calls > 0, 'con texto sí se mira la tarjeta');
});

// Pestañas al primer toque (26/12, qa/medir-pestanas-movil.mjs): con CPU 4x las 48 tarjetas de «Próximos» o «Todos»
// esperaban su HTML (/pagina/N/) y, aunque llegaba a los 2,4 s, se pintaban a los 4,8 s: los recuentos del panel cedían
// con scheduler.yield, cuya continuación va antes que cualquier tarea (también la respuesta de red). Aquí scheduler.yield
// es una microtarea, que se adelanta a toda tarea como en Chrome; la «respuesta de la página» es un setTimeout.
const renderFacetsLaterWith = (cards, root, facetTally) => {
  const def = /\n {2}async function renderFacetsLater\(v, job\) \{[\s\S]*?\n {2}\}\n/.exec(src)?.[0];
  assert.ok(def, 'no se encontró renderFacetsLater');
  const behind = /\n {2}const yieldBehindPaint = /.test(src) ? line('yieldBehindPaint') : '';
  return new Function('root', 'cards', 'facetTally', `${line('yieldTask')}\n${behind}\n${line('SLICE_MS')}\n${block('inSlices')}
    const form = {}, facetKey = () => 'clave', holdInPlace = paint => paint(), renderFacets = () => {}, showResultsTop = () => {};
    let facetCache = null, filterMoved = false, facetJob = 1, restCols = null, firstFacets = null, paintedKey = '', ready = true;
    ${def}
    return v => renderFacetsLater(v, facetJob);`)(root, cards, facetTally);
};
const withSchedulerYield = async fn => {
  const had = Object.hasOwn(globalThis, 'scheduler'), before = globalThis.scheduler;
  globalThis.scheduler = {yield: () => Promise.resolve()};
  try { return await fn(); } finally { if (had) globalThis.scheduler = before; else delete globalThis.scheduler; }
};
const tallyRun = async painting => withSchedulerYield(async () => {
  const cards = Array.from({length: 40}, (_, i) => i), root = {dataset: painting ? {cataloguePainting: 'true'} : {}};
  let answered = false, answeredBeforeEnd = false;
  const tally = () => ({add: i => { busy(5); if (i === cards.length - 1) answeredBeforeEnd = answered; }, done: () => ({})});
  const render = renderFacetsLaterWith(cards, root, tally);
  setTimeout(() => { answered = true; }, 0); // la respuesta de /pagina/N/ que espera la pintura
  assert.equal(await render({}), true);
  return answeredBeforeEnd;
});

test('con tarjetas pintándose, los recuentos del panel dejan pasar la respuesta de su página', async () => {
  assert.ok(await tallyRun(true), '40 × 5 ms de recuento no deben retener la respuesta de red hasta el final');
});

test('sin pintura pendiente, los recuentos siguen cediendo con scheduler.yield (el panel no se retrasa)', async () => {
  assert.equal(await tallyRun(false), false, 'con scheduler.yield la continuación va antes que el temporizador');
});

// Índice partido (26/12): al tocar una pestaña se baja solo la vista (indice-catalogo-vista.json: identidad, fechas,
// portada provisional y formatos) y el resto llega detrás de las tarjetas. Lo que necesita el resto lo espera.
const viewRules = () => new Function(`${line('pick')}\n${line('VIEW_KEYS')}\n${line('needsRest')}\nreturn {needsRest};`)();

test('las pestañas, el texto, las fechas, el formato y los órdenes por fecha o mercado no esperan al resto del índice', () => {
  const {needsRest} = viewRules();
  const empty = {q: '', estado: '', orden: '', paginas: '', desde: '', hasta: '', precio_min: '', precio_max: '', precio_formato: '', descuento: '', grupo: [], formato: [], tipo: [], gen: [], sub: [], grande: [], saga: [], idioma: []};
  for (const v of [{}, {estado: 'todos'}, {estado: 'proximos'}, {estado: 'novedades', orden: 'editorial'}, {orden: 'fecha_asc'}, {orden: 'ventas'}, {orden: 'valoracion_desc'},
    {q: 'amor'}, {desde: '2026-01-01', hasta: '2026-12-31'}, {formato: ['ebook']}, {formato: 'audiolibro', estado: 'todos'}]) assert.equal(needsRest({...empty, ...v}), false, JSON.stringify(v));
  for (const v of [{grupo: ['cocina']}, {tipo: 'novela'}, {saga: ['x']}, {idioma: ['idioma-en']}, {paginas: 'breve'}, {precio_min: '5'}, {precio_formato: 'ebook'}, {descuento: '20'},
    {orden: 'precio_ebook'}, {orden: 'paginas_desc'}]) assert.equal(needsRest({...empty, ...v}), true, JSON.stringify(v));
});

const addRestWith = ({fullCards, cols, rows}) => {
  const def = /\n {2}const addRest = [\s\S]*?\n {2}\}\)\(\)\.catch\(error => \{ restAdd = null; throw error; \}\)\);/.exec(src)?.[0];
  assert.ok(def, 'no se encontró addRest');
  const state = {reads: 0, markets: 0};
  const env = new Function('state', 'fullCards', `${line('yieldTask')}\n${line('SLICE_MS')}\n${block('inSlices')}\n${line('camel')}
    const ROUTE_KEYS = ['tipo', 'gen', 'sub', 'grande'], cards = fullCards, renderMarket = () => { state.markets++; };
    let restCols = ${JSON.stringify(cols)}, restAdd = null, facetCache = {key: 'viejo'}, hasDiscounts = false;
    const readRest = async () => { state.reads++; return {cols: ${JSON.stringify(cols)}, rows: ${JSON.stringify(rows)}}; };
    ${def}
    return {addRest, get restCols() { return restCols; }, get facetCache() { return facetCache; }, get hasDiscounts() { return hasDiscounts; }};`)(state, fullCards);
  return {env, state};
};

test('al llegar el resto, cada tarjeta del índice queda como con el índice entero y se olvida lo calculado con él', async () => {
  const attrs = [];
  const el = {setAttribute: (name, value) => attrs.push([name, value])};
  const dom = {dataset: {bookId: 'dom', group: 'propio'}, row: -1, memo: null};
  const a = {dataset: {bookId: 'a', published: '2026-01-01'}, row: 0, memo: {dates: ['2026-01-01'], cats: ['vieja'], route_gen: new Set(['x'])}, el};
  const b = {dataset: {bookId: 'b'}, row: 1, memo: null};
  const {env, state} = addRestWith({fullCards: [dom, a, b], cols: ['group', 'format-discounts', 'pages'], rows: [['novela', 'ebook:20:2026-12-26', '320'], ['', '', '']]});
  await Promise.all([env.addRest(), env.addRest()]);
  assert.equal(state.reads, 1, 'dos esperas, una sola descarga y una sola fusión');
  assert.equal(state.markets, 1, 'el mercado se repinta una vez (el mayor descuento sale del resto)');
  assert.deepEqual(a.dataset, {bookId: 'a', published: '2026-01-01', group: 'novela', formatDiscounts: 'ebook:20:2026-12-26', pages: '320'});
  assert.deepEqual(b.dataset, {bookId: 'b'}, 'lo vacío no se pone, como en cardsFromIndex');
  assert.deepEqual(dom.dataset, {bookId: 'dom', group: 'propio'}, 'las tarjetas del HTML ya lo traían');
  assert.deepEqual(attrs, [['data-group', 'novela'], ['data-format-discounts', 'ebook:20:2026-12-26'], ['data-pages', '320']]);
  assert.deepEqual(a.memo.dates, ['2026-01-01'], 'las fechas salen de la vista: siguen valiendo');
  assert.equal(a.memo.cats, undefined); assert.equal(a.memo.route_gen, undefined);
  assert.equal(env.restCols, null); assert.equal(env.facetCache, null); assert.equal(env.hasDiscounts, true);
});

test('si al llegar el resto ya se pidió otro estado, el panel se pinta antes con el de la pestaña (su orden es el de la primera pintura)', async () => {
  const def = /\n {2}const firstFacetsFor = [\s\S]*?\n {2}\}\)\(\)\.finally\(\(\) => \{ firstFacets = null; \}\);\n {2}async function renderFacetsLater\(v, job\) \{[\s\S]*?\n {2}\}\n/.exec(src)?.[0];
  assert.ok(def, 'no se encontró firstFacetsFor + renderFacetsLater');
  const run = new Function(`${line('yieldTask')}\n${line('SLICE_MS')}\n${block('inSlices')}
    const form = {}, cards = [1, 2, 3], painted = [], showResultsTop = () => {}, holdInPlace = paint => paint(), yieldBehindPaint = yieldTask;
    const facetKey = v => v.estado + '|' + (v.grupo || '');
    const facetTally = v => { let n = 0; return {add: () => { n++; }, done: () => ({v, n})}; };
    const renderFacets = (v, counts) => painted.push([facetKey(v), counts.n]);
    let facetCache = null, filterMoved = false, facetJob = 1, restCols = ['group'], firstFacets = null, arrive, paintedKey = '', ready = true;
    const paintDone = Promise.resolve(), rest = new Promise(done => { arrive = done; });
    const addRest = () => rest.then(() => { restCols = null; });
    ${def}
    return {renderFacetsLater, painted, next: () => ++facetJob, arrive: () => arrive()};`)();
  const tab = run.renderFacetsLater({estado: 'todos'}, 1);
  // Un género marcado antes de que llegue el resto (su apply esperaba al resto y crea su trabajo al llegar).
  const later = Promise.resolve().then(() => { run.next(); return run.renderFacetsLater({estado: 'todos', grupo: 'cocina'}, 2); });
  run.arrive();
  assert.deepEqual(await Promise.all([tab, later]), [false, true]);
  assert.deepEqual(run.painted, [['todos|', 3], ['todos|cocina', 3]]);
});

test('sin otro estado pedido, los recuentos de la pestaña se pintan una sola vez al llegar el resto', async () => {
  const def = /\n {2}const firstFacetsFor = [\s\S]*?\n {2}\}\)\(\)\.finally\(\(\) => \{ firstFacets = null; \}\);\n {2}async function renderFacetsLater\(v, job\) \{[\s\S]*?\n {2}\}\n/.exec(src)?.[0];
  assert.ok(def, 'no se encontró firstFacetsFor + renderFacetsLater');
  const run = new Function(`${line('yieldTask')}\n${line('SLICE_MS')}\n${block('inSlices')}
    const form = {}, cards = [1, 2], painted = [], showResultsTop = () => {}, holdInPlace = paint => paint(), yieldBehindPaint = yieldTask;
    const facetKey = v => v.estado, facetTally = () => ({add: () => {}, done: () => ({})}), renderFacets = v => painted.push(v.estado);
    let facetCache = null, filterMoved = false, facetJob = 1, restCols = ['group'], firstFacets = null, paintedKey = '', ready = true;
    const paintDone = Promise.resolve(), addRest = async () => { restCols = null; };
    ${def}
    return {renderFacetsLater, painted};`)();
  assert.equal(await run.renderFacetsLater({estado: 'proximos'}, 1), true);
  assert.deepEqual(run.painted, ['proximos']);
});
