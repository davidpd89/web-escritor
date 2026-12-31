// El motor de filtros (bloque <motor-filtros> de assets/reading-catalogue.js) cuenta con máscaras y resultados guardados
// (29/12). Aquí se ejecuta el bloque REAL contra la cuenta ingenua, libro a libro y sin guardar nada, con cientos de
// combinaciones al azar (semilla fija): mismos libros, mismo orden, mismos recuentos y mismos límites.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8').replaceAll('\r\n', '\n');
const cut = (from, to) => { const i = src.indexOf(from), j = src.indexOf(to, i); assert.ok(i >= 0 && j > i, `no se encontró ${from}`); return src.slice(i, j); };
const rules = cut('// <reglas-catalogo>', '// </reglas-catalogo>');
const motor = cut('  // <motor-filtros>', '  // </motor-filtros>');
const between = cut('  const cardRoutes = card =>', '  function facetValues(card, k) {');
const facetValues = cut('  function facetValues(card, k) {', '  let dateLimits');

let seed = 20261229;
const rnd = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 2147483648 * n); };
const some = (list, max) => [...new Set(Array.from({ length: rnd(max + 1) }, () => list[rnd(list.length)]))];

const NAMES = { tipo: ['t0', 't1', 't2'], gen: ['g0', 'g1', 'g2', 'g3', 'g4'], sub: ['s0', 's1', 's2', 's3', 's4', 's5'], grande: ['novela', 'comic', 'infantil'] };
const VALUES = { grupo: ['a', 'b', 'c'], genero: ['x', 'y', 'z'], formato: ['tapa-dura', 'tapa-blanda', 'ebook'] };
const idx = (k, max) => some(NAMES[k].map((_, i) => i), max).join(',');
const routeData = { names: Object.fromEntries(Object.entries(NAMES).map(([k, l]) => [k, l.map(x => [x])])), routes: Array.from({ length: 40 }, () => `${idx('tipo', 2)}|${idx('gen', 2)}|${idx('sub', 2)}|${idx('grande', 2)}`) };
const books = n => Array.from({ length: n }, (_, i) => ({ order: i, dataset: {
  bookId: 'b' + i, rutas: some(routeData.routes.map((_, r) => r), 4).join(' '), group: some(VALUES.grupo, 2).join(' '), categories: some(VALUES.genero, 2).join(' '), formats: some(VALUES.formato, 3).join(' '),
  pages: String([0, 100, 300, 500, 900][rnd(5)]), published: `20${24 + rnd(4)}-0${1 + rnd(9)}-1${rnd(10)}`, formatPrices: some(VALUES.formato, 3).map(f => f + ':' + (300 + rnd(3000))).join(' '),
} }));

// Lo de alrededor del bloque, reducido a lo que toca: base por estado, páginas, fechas y precio.
const build = (cards, state, extra = []) => new Function('cards', 'state', 'routeData', 'extra', `${rules}
  const ROUTE_KEYS = catalogueRules.ROUTE_KEYS, FACETS = ['grupo', 'genero', 'formato', ...extra, ...ROUTE_KEYS], ROUTE_FACETS = ROUTE_KEYS, effectiveView = catalogueRules.view, pick = catalogueRules.pick, routeTable = catalogueRules.routeTable(routeData);
  let cardsEpoch = 0, marketEpoch = 0, restCols = null, fuzzyQuery = null, fuzzyStart = false;
  const today = () => state.day, form = {querySelector: () => ({})};
  const memoFor = card => card.memo || (card.memo = {}), cardGroups = c => catalogueRules.groups(c.dataset), cardCategories = c => catalogueRules.categories(c.dataset);
  const cardFormats = c => new Set((c.dataset.formats || '').split(' ')), formatPrices = c => catalogueRules.formatPrices(c.dataset), priceFormats = v => v.precio_formato ? [v.precio_formato] : pick(v.formato);
  const boundsOf = c => catalogueRules.bounds(c.dataset), lowerOf = c => boundsOf(c).lower;
  const rangeOf = c => { const p = Number(c.dataset.pages); return !p ? '' : p < 200 ? 'breve' : p < 400 ? 'media' : p < 600 ? 'larga' : 'muy-larga'; };
  const priceOk = (c, v) => { if (!v.precio_min && !v.precio_max) return true; const min = Number(v.precio_min || 0) * 100, max = v.precio_max ? Number(v.precio_max) * 100 : Infinity, f = priceFormats(v); return [...formatPrices(c)].some(([k, p]) => (!f.length || f.includes(k)) && p >= min && p <= max); };
  const baseMatch = (c, v) => { state.base++; return catalogueRules.inView(c.dataset, v, today()) && (!v.paginas || v.paginas === rangeOf(c)) && (!v.desde || boundsOf(c).upper >= v.desde) && (!v.hasta || lowerOf(c) <= v.hasta) && priceOk(c, v); };
${between}${facetValues}${motor}
  // La cuenta ingenua (la que hacía la web hasta el 29/12).
  const matches = (card, v) => baseMatch(card, v) && FACETS.every(k => facetMatch(card, v, k));
  const naive = v => {
    const totalsBy = new Map(FACETS.map(k => [k, new Set()])), countsBy = new Map(FACETS.map(k => [k, new Map()])), pageCounts = new Map();
    const bump = (k, x) => countsBy.get(k).set(x, (countsBy.get(k).get(x) || 0) + 1);
    const perFormat = !v.precio_formato && Boolean(v.precio_min || v.precio_max), fmts = priceFormats(v);
    let anyRange = false, lowPrice = Infinity, highPrice = -Infinity, lowDate = '', highDate = '';
    for (const card of cards) {
      if (rangeOf(card)) anyRange = true;
      for (const k of FACETS) for (const x of facetValues(card, k)) totalsBy.get(k).add(x);
      const plain = ['grupo', 'genero'].filter(k => !facetMatch(card, v, k)), fine = routesMatch(card, v), ok = !plain.length && fine, format = facetMatch(card, v, 'formato');
      if (ok && format && baseMatch(card, {...v, paginas: ''}) && rangeOf(card)) pageCounts.set(rangeOf(card), (pageCounts.get(rangeOf(card)) || 0) + 1);
      if (ok) for (const x of facetValues(card, 'formato')) if (baseMatch(card, perFormat ? {...v, formato: [x]} : v)) bump('formato', x);
      if (ok && format && baseMatch(card, {...v, precio_min: '', precio_max: ''})) for (const [f, c] of formatPrices(card)) if (!fmts.length || fmts.includes(f)) { lowPrice = Math.min(lowPrice, c); highPrice = Math.max(highPrice, c); }
      if (ok && format && baseMatch(card, {...v, desde: '', hasta: ''})) { const b = boundsOf(card); if (!lowDate || b.lower < lowDate) lowDate = b.lower; if (b.upper > highDate) highDate = b.upper; }
      if (plain.length > 1 || !format || !baseMatch(card, v)) continue;
      if (!plain.length) for (const k of ROUTE_FACETS) for (const x of catalogueRules.routeValues(cardRoutes(card), v, ROUTE_FACETS, k)) bump(k, x);
      if (fine) for (const k of plain.length ? plain : ['grupo', 'genero']) for (const x of facetValues(card, k)) bump(k, x);
    }
    return {totalsBy, countsBy, pageCounts, anyRange, lowPrice, highPrice, lowDate, highDate};
  };
  const tally = v => { const t = facetTally(v); for (const card of cards) t.add(card); return t.done(); };
  const kids = (hits, v) => { const t = routeTally(routeState(v)); hits.forEach(t.add); return t.into(new Map(ROUTE_FACETS.map(k => [k, new Map()]))); };
  return {FACETS, matches, naive, tally, matcher, inOrder, kids, changeDay: d => { state.day = d; }, restArrives: () => { restCols = null; }, restMissing: () => { restCols = ['x']; }};`)(cards, state, routeData, extra);

const plainCounts = counts => ({ ...counts, totalsBy: [...counts.totalsBy].map(([k, s]) => [k, [...s].sort()]), countsBy: [...counts.countsBy].map(([k, m]) => [k, [...m].sort((a, b) => a[0] < b[0] ? -1 : 1)]), pageCounts: [...counts.pageCounts].sort() });
const randomState = () => ({
  estado: ['', 'todos', 'proximos', 'novedades'][rnd(4)], orden: ['editorial', 'fecha_asc'][rnd(2)], paginas: rnd(4) ? '' : 'media', desde: rnd(5) ? '' : '2025-03-01', hasta: rnd(5) ? '' : '2026-10-01',
  precio_min: rnd(5) ? '' : '8', precio_max: rnd(5) ? '' : '20', precio_formato: rnd(6) ? '' : 'ebook',
  grupo: rnd(3) ? [] : some(VALUES.grupo, 2), genero: rnd(3) ? [] : some(VALUES.genero, 2), formato: rnd(3) ? [] : some(VALUES.formato, 2),
  ...Object.fromEntries(Object.entries(NAMES).map(([k, l]) => [k, rnd(2) ? [] : some(l, 2)])),
});

test('mismos libros, recuentos y límites que contando libro a libro, con 400 combinaciones', () => {
  const cards = books(300), env = build(cards, { day: '2026-12-29', base: 0 });
  let withHits = 0;
  for (let i = 0; i < 400; i++) {
    const v = randomState(), label = JSON.stringify(v), hits = cards.filter(env.matcher(v));
    assert.deepEqual(hits.map(c => c.order), cards.filter(c => env.matches(c, v)).map(c => c.order), 'libros: ' + label);
    const wanted = env.naive(v);
    assert.deepEqual(plainCounts(env.tally(v)), plainCounts(wanted), 'recuentos: ' + label);
    for (const [k, counts] of env.kids(hits, v)) for (const [x, n] of counts) if (!v[k].length) assert.equal(n, wanted.countsBy.get(k).get(x), `cascada ${k}=${x}: ${label}`);
    if (hits.length) withHits++;
  }
  assert.ok(withHits > 80, `solo ${withHits} combinaciones con libros: la prueba no mira nada`);
});

test('el orden guardado es el mismo que ordenar los aciertos', () => {
  const cards = books(300), env = build(cards, { day: '2026-12-29', base: 0 });
  for (let i = 0; i < 120; i++) {
    const v = randomState(), way = v.orden === 'fecha_asc' ? 1 : -1, compare = (a, b) => way * (a.dataset.published < b.dataset.published ? -1 : a.dataset.published > b.dataset.published ? 1 : 0) || a.order - b.order;
    const hits = cards.filter(env.matcher(v));
    assert.deepEqual(env.inOrder([...hits], v, compare).map(c => c.order), [...hits].sort(compare).map(c => c.order), JSON.stringify(v));
  }
});

test('lo guardado se olvida al cambiar el día y al llegar el resto del índice', () => {
  const cards = books(300), env = build(cards, { day: '2026-12-29', base: 0 }), v = { estado: '', grupo: [], genero: [], formato: [], tipo: [], gen: [], sub: [], grande: [] };
  env.tally(v); env.changeDay('2024-06-15');
  assert.deepEqual(plainCounts(env.tally(v)), plainCounts(env.naive(v)), 'con otro día');
  env.restMissing(); env.tally(v);
  for (const card of cards) { card.dataset.categories = 'z'; card.dataset.rutas = '3'; card.memo = null; }
  env.restArrives(); env.changeDay('2024-06-16');
  assert.deepEqual(plainCounts(env.tally(v)), plainCounts(env.naive(v)), 'con el resto');
});

test('otro toque en una casilla no vuelve a mirar estado, texto, fechas ni precio de cada libro', () => {
  const cards = books(300), state = { day: '2026-12-29', base: 0 }, env = build(cards, state), v = { estado: '', grupo: [], genero: [], formato: [], tipo: [], gen: [], sub: [], grande: [] };
  env.tally(v); const first = state.base;
  assert.ok(first > 0);
  env.tally({ ...v, grande: ['novela'] }); cards.filter(env.matcher({ ...v, gen: ['g1'] }));
  assert.equal(state.base, first);
});

test('la casilla «Sagas» promete los mismos libros que enseña al marcarla, con los tomos por salir', () => {
  const cards = books(300);
  for (const card of cards) if (card.order % 3 === 0) card.dataset.categories += ' de-saga';
  const env = build(cards, { day: '2026-12-29', base: 0 }, ['saga']);
  let upcoming = 0;
  for (let i = 0; i < 200; i++) {
    const v = { ...randomState(), saga: [] }, shown = v.estado || 'publicados', marked = { ...v, saga: ['de-saga'], estado: shown === 'publicados' ? 'todos' : shown };
    // Las rutas de Amazon y el resto de casillas marcadas también cuentan: el número es el de marcarla con todo lo demás puesto.
    const wanted = cards.filter(c => env.matches(c, marked)).length;
    assert.equal(env.tally(v).countsBy.get('saga').get('de-saga') || 0, wanted, JSON.stringify(v));
    if (!v.estado && wanted > cards.filter(c => env.matches(c, { ...marked, estado: '' })).length) upcoming++;
  }
  assert.ok(upcoming > 5, `solo ${upcoming} combinaciones con tomos por salir: la prueba no mira nada`);
});
