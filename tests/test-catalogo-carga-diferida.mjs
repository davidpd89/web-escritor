// Carga y filtros del catálogo (26/12/2026): lo que no cambia un resultado no se recalcula. Se prueban las funciones
// reales extraídas de assets/reading-catalogue.js (como tests/test-catalogo-trozos.mjs). Con el código de antes fallan:
// el orden entraba en la clave de los recuentos, cada refresco del mercado cambiaba su época aunque no cambiara nada, y
// cada refresco volvía a validar enlaces y a formatear el día de Madrid por cada oferta.
// Lo visible (casillas de Amazon creadas al primer toque, mercado tras la carga, mismas tarjetas, recuentos y URL que
// antes) lo comprueba en el navegador qa/carga-filtros-paridad.mjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8');
const line = name => { const m = new RegExp(`\\n {2}const ${name} = [^\\n]*`).exec(src); assert.ok(m, `no se encontró ${name}`); return m[0]; };
const block = name => { const m = new RegExp(`\\n {2}const ${name} = [\\s\\S]*?\\n {2}};`).exec(src); assert.ok(m, `no se encontró ${name}`); return m[0]; };
const fn = name => { const m = new RegExp(`\\n {2}function ${name}\\(\\) \\{[\\s\\S]*?\\n {2}\\}\\n`).exec(src); assert.ok(m, `no se encontró function ${name}`); return m[0]; };
const optional = name => new RegExp(`\\n {2}const ${name} = `).test(src) ? line(name) : '';

test('el orden no entra en la clave de los recuentos del panel (ordenar no vuelve a contar el catálogo)', () => {
  const facetKey = new Function(`let cardsEpoch = 3, marketEpoch = 2; const today = () => '2026-12-26';\n${line('facetKey')}\nreturn facetKey;`)();
  const v = {q: '', estado: '', orden: 'editorial', grupo: [], tipo: ['novela'], formato: []};
  assert.equal(facetKey({...v, orden: 'paginas_asc'}), facetKey(v), 'cambiar el orden no cambia ningún recuento');
  assert.notEqual(facetKey({...v, tipo: ['comic']}), facetKey(v), 'un filtro sí');
  assert.notEqual(facetKey({...v, q: 'tolkien'}), facetKey(v), 'el texto buscado sí');
});

// renderMarket con lo justo a su alrededor: listas del mercado y validez de cada entrada decidida por la prueba.
const marketEnv = () => new Function('valid', `
  const root = {querySelectorAll: () => []}, fields = [], cards = [], restCols = ['x'], hasDiscounts = false, readingOffers = {pending: false};
  const validRank = r => valid.has(r), validOffer = o => valid.has(o), validRating = r => valid.has(r), fresh = () => true;
  const ratingSource = r => r.fuente, setField = () => {}, matchingOffers = () => [];
  let market = {offers: [], ratings: [], sales_ranks: []}, offersIndex, ratingsIndex, ranksIndex, marketEpoch = 0, marketSeen = '', marketAdopted = 0;
  ${fn('renderMarket')}
  return {
    render: () => renderMarket(), epoch: () => marketEpoch, offers: () => offersIndex,
    set: m => { market = m; }, adopt: () => { marketAdopted++; },
  };`);

test('refrescar el mercado sin que cambie lo que vale no cambia su época (no se vuelve a filtrar ni a contar)', () => {
  const offer = {libro_id: 'a', formato: 'ebook'}, other = {libro_id: 'b', formato: 'audiolibro'}, rating = {libro_id: 'a', fuente: 'amazon'};
  const valid = new Set([offer, rating]), env = marketEnv()(valid);
  env.set({offers: [offer, other], ratings: [rating], sales_ranks: []}); env.adopt();
  assert.equal(env.render(), true, 'la primera vez sí cambia');
  const epoch = env.epoch();
  assert.equal(env.render(), false, 'el refresco de cada minuto, sin cambios, no pide volver a aplicar');
  assert.equal(env.epoch(), epoch, 'ni cambia la clave de los recuentos');
  assert.deepEqual([...env.offers().keys()], ['a'], 'los índices se rehacen igual');
  valid.delete(offer); valid.add(other);
  assert.equal(env.render(), true, 'caduca una oferta y vale otra: cambia aunque sean las mismas cuántas');
  assert.ok(env.epoch() > epoch);
  assert.deepEqual([...env.offers().keys()], ['b']);
  const after = env.epoch();
  env.adopt();
  assert.equal(env.render(), true, 'un mercado adoptado de nuevo (más tarjetas) también cuenta como cambio');
  assert.ok(env.epoch() > after);
});

// Las definiciones de antes (26/12, origin/main), para comparar resultados.
const before = new Function(`
  const stamp = s => typeof s === 'string' && /T.*(?:Z|[+-]\\d\\d:\\d\\d)$/.test(s) ? Date.parse(s) : NaN;
  const fresh = (e, hours) => { const start = stamp(e.actualizado_en), end = stamp(e.caduca_en), now = Date.now(); return Number.isFinite(start) && Number.isFinite(end) && start <= now && end > now && end > start && end - start <= hours * 3600000 && now - start <= hours * 3600000; };
  const safeURL = (raw, hosts, path) => { try { const u = new URL(raw); return u.protocol === 'https:' && !u.username && !u.password && !u.port && hosts.includes(u.hostname) && path.test(u.pathname) ? u : null; } catch { return null; } };
  const validOffer = o => { const u = safeURL(o.url, ['amazon.es', 'www.amazon.es'], /\\/(?:dp|gp\\/product)\\/[A-Z0-9]{10}(?:\\/|$)/); return fresh(o, 24) && o.moneda === 'EUR' && o.tipo === 'compra' && ['tapa-blanda', 'tapa-dura', 'bolsillo', 'ebook', 'audiolibro'].includes(o.formato) && Number.isSafeInteger(o.precio_centimos) && o.precio_centimos > 0 && o.precio_centimos < 100000000 && u && /^[A-Za-z0-9-]+$/.test(u.searchParams.get('tag') || ''); };
  const ratingSource = r => ['google_books', 'hardcover', 'amazon'].includes(r.fuente) ? r.fuente : !r.fuente || r.fuente === 'goodreads' ? 'goodreads' : null;
  const validRating = r => {
    if (!fresh(r, 720) || !Number.isFinite(r.puntuacion) || r.puntuacion < 1 || r.puntuacion > 5 || !Number.isSafeInteger(r.numero_valoraciones) || r.numero_valoraciones < (r.fuente === 'amazon' ? 1 : 5)) return false;
    const source = ratingSource(r);
    if (source === 'goodreads') return Boolean(safeURL(r.url, ['www.goodreads.com', 'goodreads.com'], /^\\/book\\/show\\/\\d/));
    if (source === 'google_books') { const link = safeURL(r.url, ['books.google.com'], /^\\/books$/); return Boolean(link && /^[A-Za-z0-9_-]{1,150}$/.test(link.searchParams.get('id') || '')); }
    if (source === 'hardcover') return Boolean(safeURL(r.url, ['hardcover.app', 'www.hardcover.app'], /^\\/books\\/[a-z0-9]+(?:-[a-z0-9]+)*$/));
    if (source === 'amazon') return Boolean(safeURL(r.url, ['www.amazon.es', 'amazon.es'], /^\\/dp\\/[A-Z0-9]{10}$/));
    return false;
  };
  return {validOffer, validRating};`)();

const now = () => new Date(Date.now() - 3600000).toISOString(), until = h => new Date(Date.now() + h * 3600000).toISOString();
const offer = (over = {}) => ({libro_id: 'x', url: 'https://www.amazon.es/dp/B0ABCDEFGH?tag=dpd-21', moneda: 'EUR', tipo: 'compra', formato: 'ebook', precio_centimos: 999, actualizado_en: now(), caduca_en: until(20), ...over});
const rating = (over = {}) => ({libro_id: 'x', fuente: 'amazon', url: 'https://www.amazon.es/dp/B0ABCDEFGH', puntuacion: 4.2, numero_valoraciones: 30, actualizado_en: now(), caduca_en: until(600), ...over});
const OFFERS = [offer(), offer({url: 'https://evil.example/dp/B0ABCDEFGH?tag=x'}), offer({url: 'https://www.amazon.es/dp/B0ABCDEFGH'}), offer({url: 'http://www.amazon.es/dp/B0ABCDEFGH?tag=a'}),
  offer({moneda: 'USD'}), offer({formato: 'cd'}), offer({precio_centimos: 0}), offer({precio_centimos: 1.5}), offer({tipo: 'alquiler'}), offer({caduca_en: until(-1)}), offer({actualizado_en: 'ayer'}),
  offer({url: 'no es un enlace'}), offer({url: 'https://amazon.es/gp/product/B0ABCDEFGH/?tag=a-b'})];
const RATINGS = [rating(), rating({numero_valoraciones: 0}), rating({puntuacion: 6}), rating({fuente: 'goodreads', url: 'https://www.goodreads.com/book/show/12', numero_valoraciones: 5}),
  rating({fuente: 'goodreads', url: 'https://www.goodreads.com/book/show/12', numero_valoraciones: 4}), rating({fuente: 'google_books', url: 'https://books.google.com/books?id=abc_D-1', numero_valoraciones: 9}),
  rating({fuente: 'google_books', url: 'https://books.google.com/books?id=a b', numero_valoraciones: 9}), rating({fuente: 'hardcover', url: 'https://hardcover.app/books/el-nombre', numero_valoraciones: 9}),
  rating({fuente: 'otra', numero_valoraciones: 9}), rating({caduca_en: until(-2)}), rating({url: 'https://www.amazon.es/gp/product/B0ABCDEFGH'})];

const validators = urlCtor => new Function('URL', `${line('stamp')}
${line('fresh')}
${line('safeURL')}
${optional('shapeOk')}
${optional('offerShape')}
${line('validOffer')}
${line('ratingSource')}
${block('validRating')}
return {validOffer, validRating};`)(urlCtor);

test('ofertas y valoraciones valen exactamente lo mismo que antes', () => {
  const now = validators(URL);
  // Antes una oferta sin enlace válido daba `null` y ahora `false`: solo se usan en filter, some y &&.
  const ok = f => x => Boolean(f(x));
  assert.deepEqual(OFFERS.map(ok(now.validOffer)), OFFERS.map(ok(before.validOffer)));
  assert.deepEqual(RATINGS.map(ok(now.validRating)), RATINGS.map(ok(before.validRating)));
  assert.ok(OFFERS.map(now.validOffer).some(Boolean) && RATINGS.map(now.validRating).some(Boolean), 'hay casos válidos en la batería');
});

test('el enlace de cada oferta o valoración se analiza una sola vez, no en cada refresco', () => {
  let parsed = 0;
  const Counting = class extends URL { constructor(...a) { super(...a); parsed++; } };
  const now = validators(Counting), list = [offer(), offer({formato: 'audiolibro'})], ratings = [rating()];
  for (let i = 0; i < 5; i++) { list.forEach(now.validOffer); ratings.forEach(now.validRating); }
  // 30/12: el enlace de Amazon de siempre en una valoración se reconoce sin análisis; solo los demás lo necesitan.
  assert.equal(parsed, 2, `${parsed} análisis de URL para 3 entradas en 5 refrescos`);
  const expired = offer(); expired.caduca_en = until(-1);
  assert.equal(now.validOffer(expired), false, 'la vigencia se sigue mirando en cada refresco');
});

test('cada fecha distinta del mercado se interpreta una sola vez, no por entrada ni por refresco', () => {
  let parsed = 0;
  const Counting = class extends Date { static parse(s) { parsed++; return Date.parse(s); } };
  const {validRating} = new Function('Date', `${line('stamp')}\n${line('fresh')}\n${line('safeURL')}\n${optional('shapeOk')}\n${line('ratingSource')}\n${block('validRating')}\nreturn {validRating};`)(Counting);
  const dates = {actualizado_en: now(), caduca_en: until(600)}, list = Array.from({length: 200}, () => rating(dates));
  for (let i = 0; i < 3; i++) assert.equal(list.filter(validRating).length, 200);
  assert.equal(parsed, 2, `${parsed} lecturas para 2 fechas distintas en 200 valoraciones y 3 refrescos`);
  assert.equal(validRating(rating({caduca_en: until(-1)})), false, 'una caducada sigue sin valer');
});

test('el día de Madrid de los descuentos se calcula una vez por minuto, con el mismo resultado', () => {
  const m = /\n {2}let dayMinute[^\n]*\n {2}const madridDay = [^\n]*\n {2}api\.current = [^\n]*/.exec(src)?.[0] || /\n {2}api\.current = [^\n]*/.exec(src)[0];
  let formats = 0;
  const madrid = {format: d => { formats++; return new Intl.DateTimeFormat('sv-SE', {timeZone: 'Europe/Madrid'}).format(d); }};
  const api = new Function('madrid', `const MAX_DAYS = 3, api = {checked: null};\n${m}\nreturn api;`)(madrid);
  const day = n => new Intl.DateTimeFormat('sv-SE', {timeZone: 'Europe/Madrid'}).format(new Date(Date.now() - n * 864e5));
  assert.deepEqual([0, 1, 3, 4, 10].map(n => api.current(day(n))), [true, true, true, false, false]);
  assert.equal(api.current('26/12/2026'), false);
  for (let i = 0; i < 100; i++) api.current(day(1));
  assert.ok(formats <= 2, `${formats} formateos del día para 106 comprobaciones`);
});

// «Sagas» enciende «Incluir próximamente» y al quitarla lo apaga, salvo que el visitante lo haya puesto a mano (QA de #3216).
// Cada paso es lo que hace la página: onBox al marcar o desmarcar, el conmutador cambia el campo y luego apply() → sagaLeft().
const sagaEnv = () => new Function(`
  const view = {value: ''}, saga = {checked: false, dataset: {facet: 'saga'}}, fields = [];
  const viewField = () => view, values = () => ({estado: view.value}), effectiveView = v => v.estado || 'publicados', boxesOf = () => [saga];
  let sagaView = false;
  ${block('onBox')}
  ${line('sagaLeft')}
  const apply = () => sagaLeft();
  return {
    saga: on => { saga.checked = on; onBox(saga); apply(); return view.value; },
    toggle: () => { view.value = view.value === 'todos' ? '' : 'todos'; apply(); return view.value; },
  };`)();

test('«Sagas» apaga al irse el «Incluir próximamente» que puso ella, nunca el puesto a mano', () => {
  let p = sagaEnv();
  assert.equal(p.saga(true), 'todos', 'Sagas lo enciende');
  assert.equal(p.saga(false), '', 'y al quitarla lo apaga');
  p = sagaEnv();
  p.toggle(); p.saga(true);
  assert.equal(p.saga(false), 'todos', 'ya puesto a mano antes de Sagas: sigue');
  p = sagaEnv();
  p.saga(true); p.toggle(); p.toggle();
  assert.equal(p.saga(false), 'todos', 'apagado y vuelto a poner a mano con Sagas marcada: sigue');
  p = sagaEnv();
  p.saga(true); p.toggle();
  assert.equal(p.saga(false), '', 'apagado a mano: sigue apagado');
  assert.equal(p.saga(true), 'todos', 'y volver a marcar Sagas lo enciende otra vez');
  assert.equal(p.saga(false), '');
});

test('con la página quieta el mercado no se revisa cada minuto: solo al adoptarlo o al vencer (o empezar) una entrada', () => {
  const clock = {now: 1000};
  const env = new Function('Date', `
    let market = {offers: [], ratings: [], sales_ranks: []}, marketAdopted = 0;
    const stamp = s => s ?? NaN;
    ${/\n {2}let marketUntil = [^\n]*/.exec(src)[0]}${block('marketDue')}
    return {due: marketDue, adopt: m => { market = m; marketAdopted++; }};`)({now: () => clock.now});
  assert.equal(env.due(), true, 'la primera vez se revisa');
  clock.now = 9e9;
  assert.equal(env.due(), false, 'sin entradas no vuelve a hacer falta');
  clock.now = 1000;
  env.adopt({offers: [{actualizado_en: 500, caduca_en: 5000}], ratings: [{actualizado_en: 3000, caduca_en: 9000}], sales_ranks: []});
  assert.equal(env.due(), true, 'al adoptarlo sí');
  const seen = [];
  for (let t = 2000; t <= 10000; t += 1000) { clock.now = t; if (env.due()) seen.push(t); }
  assert.deepEqual(seen, [3000, 5000, 9000], 'después, solo cuando empieza o vence alguna');
});

test('el estado de las ofertas no avisa al catálogo cada minuto si no ha cambiado (avisar vuelve a filtrar todo)', () => {
  const m = /\n {2}const state = [^\n]*\n {2}const refresh = [^\n]*/.exec(src);
  assert.ok(m, 'no se encontró el aviso de readingOffers');
  const env = new Function(`
    const api = {pending: true, prune() {}}, listeners = []; let day = 1, calls = 0; const madridDay = () => day;
    listeners.push(() => { calls++; });
    ${m[0]}
    return {api, refresh, calls: () => calls, nextDay: () => { day++; }};`)();
  env.refresh(); env.refresh();
  assert.equal(env.calls(), 0);
  env.api.pending = false; env.refresh(); env.refresh();
  assert.equal(env.calls(), 1, 'al llegar el estado se avisa una vez');
  env.nextDay(); env.refresh(); env.refresh();
  assert.equal(env.calls(), 2, 'al cambiar el día caducan ofertas: se avisa');
});
