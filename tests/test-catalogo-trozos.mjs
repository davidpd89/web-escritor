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
    let facetCache = null, filterMoved = false, facetJob = 1;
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
