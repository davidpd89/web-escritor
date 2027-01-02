// Referencia pura del motor de filtros de /recomendaciones/ (R5-5, oráculo de paridad, Fable 18/11 §2.1).
//
// Copia fiel, sin DOM, de matches/compare/renderFacets de assets/reading-catalogue.js: mismos datos que lee el motor
// (el `dataset` de cada ficha) y la misma consulta (los valores del formulario). No cambia comportamiento: si el motor
// cambia, qa/catalogue-filter-parity.mjs lo detecta contra la página real y esta copia se actualiza en la misma PR.
//
// filtrar(libros, consulta, ctx) → { ids, total, facetas }
//   libros: [{ bookId, title, author, isbn, search, published, publishedMonth, year, pages, categories, formats,
//              group, formatPrices, formatDiscounts }] en el orden del DOM al hidratar (el orden original).
//   consulta: { q, estado, orden, paginas, novedad, desde, hasta, valoracion, precio_min, precio_max, precio_formato,
//               descuento, formato: [], grupo: [], genero: [], edad: [] }
//   ctx: { today: 'AAAA-MM-DD', offersChecked: 'AAAA-MM-DD' (último barrido), offersFor(id) → [{formato, pct}], ratingFor(id) → nota|null, rankFor(id) → puesto|null }
//        Sin mercado (la QA lo vacía), los tres devuelven vacío.

// Vista por defecto, portada provisional, grupos y orden por precio: las reglas de la web, no una copia (23/12).
import {reglas} from './lib/reglas-catalogo.mjs';

export const FACETS = ['grupo', 'genero', 'edad', 'formato'];
const OFFER_MAX_DAYS = 3;

export const normalize = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLocaleLowerCase('es').replace(/,/g, ' ').replace(/\s+/g, ' ').trim();
export const searchQuery = s => {
  const candidate = s.trim().replace(/^ISBN(?:-13)?\s*:?\s*/i, '');
  if (/^97[89](?:[\s-]*\d){10}$/.test(candidate)) return candidate.replace(/[\s-]/g, '');
  // Un trozo de ISBN con guiones («978-84-01») busca como sus cifras seguidas.
  return normalize(s).split(' ').map(w => /^97[89](?:-?\d)+-?$/.test(w) ? w.replace(/-/g, '') : w).join(' ');
};
const pick = x => Array.isArray(x) ? x : x ? [x] : [];
const isDay = s => /^\d{4}-\d{2}-\d{2}$/.test(s || '');

export function filtrar(libros, consulta, ctx = {}) {
  let v = consulta;
  const today = ctx.today;
  const offersFor = ctx.offersFor || (() => []);
  const ratingFor = ctx.ratingFor || (() => null);
  const rankFor = ctx.rankFor || (() => null);
  const ageDays = s => isDay(s) ? (Date.parse(today + 'T00:00:00Z') - Date.parse(s + 'T00:00:00Z')) / 86400000 : NaN;
  // «Novedades · 7 días»: fecha exacta entre hoy-6 y hoy (Madrid); mes o año sueltos no cuentan.
  const inWeek = s => { const days = ageDays(s); return days >= 0 && days < 7; };
  const isNew = (s, window) => { const days = ageDays(s); return window === 'proximamente' ? days < 0 : days >= 0 && (window === '15' ? days < 15 : days <= Number(window)); };
  // «formato:%» sin fecha = reconfirmada en el último barrido (ctx.offersChecked, de ofertas-estado.json).
  const offerCurrent = own => { const checked = own || ctx.offersChecked; return isDay(checked) && (Date.parse(today) - Date.parse(checked)) / 864e5 <= OFFER_MAX_DAYS; };
  const formatDiscounts = b => (b.formatDiscounts || '').split(' ').filter(Boolean).map(x => x.split(':')).filter(([, , checked]) => offerCurrent(checked)).map(([formato, pct]) => ({formato, pct: Number(pct)}));
  const cats = b => b.categories.split(' ');
  const formatsOf = b => new Set([...(b.formats || '').split(' '), ...offersFor(b.bookId).map(o => o.formato)]);
  const matchingOffers = b => [...offersFor(b.bookId), ...formatDiscounts(b)].filter(o => (!priceFormats().length || priceFormats().includes(o.formato)) && (!v.descuento || o.pct >= Number(v.descuento)));
  const ratingOk = b => { if (!v.valoracion) return true; const r = ratingFor(b.bookId); return r != null && (v.valoracion === 'menos-3' ? r < 3 : r >= Number(v.valoracion)); };
  const formatPrices = b => new Map((b.formatPrices || '').split(' ').filter(Boolean).map(x => x.split(':')).map(([f, c]) => [f, Number(c)]));
  const priceFormats = () => v.precio_formato ? [v.precio_formato] : pick(v.formato);
  const priceOf = (b, formats) => { const prices = [...formatPrices(b)].filter(([f]) => !formats.length || formats.includes(f)).map(([, c]) => c); return prices.length ? Math.min(...prices) : null; };
  const priceOk = b => {
    if (!v.precio_min && !v.precio_max) return true;
    const min = v.precio_min ? Math.round(Number(v.precio_min) * 100) : 0, max = v.precio_max ? Math.round(Number(v.precio_max) * 100) : Infinity, formats = priceFormats();
    return [...formatPrices(b)].some(([f, c]) => (!formats.length || formats.includes(f)) && c >= min && c <= max);
  };
  const bounds = reglas.bounds;
  const rangeOf = b => { const pages = Number(b.pages); return !pages ? '' : pages < 200 ? 'breve' : pages < 400 ? 'media' : pages < 600 ? 'larga' : 'muy-larga'; };
  // Sin puntos, espacios, guiones ni apóstrofos: «JK» encuentra «J.K. Rowling» (#2121).
  const compact = s => normalize(s).replace(/[^\p{L}\p{N}]+/gu, '');
  // Cada palabra por separado: «allende isabel» encuentra a Isabel Allende.
  const terms = searchQuery(v.q || '').split(' ');
  const searchOf = b => normalize(b.search || `${b.title} ${b.author} ${b.publisher || ''} ${b.isbn || ''}`);
  // Relevancia y erratas, igual que el motor (#2556): palabra exacta > inicio de palabra; autor 3, título 2, editorial 1.
  const wordsOf = s => normalize(s || '').split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const fieldWords = b => [wordsOf(b.author), wordsOf(b.title), wordsOf(b.publisher)];
  const FIELD_WEIGHT = [3, 2, 1];
  const rawWords = (v.q || '').toLocaleLowerCase('es').split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const LEADING = /^(?:el|la|los|las|lo|un|una|unos|unas|don|dona) /;
  // Serie o marca («harry potter»): diez títulos o más empiezan por lo buscado y solo cuenta el título entero (01/01).
  const askedText = wordsOf(terms.join(' ')).join(' ');
  const startsAsked = s => (s + ' ').startsWith(askedText + ' ') || (s.replace(LEADING, '') + ' ').startsWith(askedText + ' ');
  let series = false;
  const relevance = b => {
    let score = 0;
    const fields = fieldWords(b), long = terms.some(term => term.length > 2);
    for (const term of terms) {
      if (long && term.length <= 2) continue;
      const flat = compact(term);
      let best = 0;
      const max = fuzzy ? fuzzyMax(term) : 0;
      fields.forEach((words, i) => { for (const w of words) { const s = w === term || w === flat ? 4 : w.startsWith(term) || (flat && w.startsWith(flat)) ? 2 : max && nearTerm(term, w, max) ? (nearWord(term, w, 1) ? 1.5 : 1) : 0; if (s * FIELD_WEIGHT[i] > best) best = s * FIELD_WEIGHT[i]; } });
      score += best;
    }
    // Con erratas manda tener todas las palabras seguidas en un mismo campo: «harry poter» es «Harry Potter» (02/01).
    if (fuzzy && terms.length > 1 && fields.some(words => words.some((_, at) => terms.every((term, k) => nearWord(term, words[at + k] || '', fuzzyMax(term)))))) score += 9;
    const asked = askedText, full = wordsOf(b.title || '').join(' '), whole = full === asked || full.replace(LEADING, '') === asked, head = wordsOf((b.title || '').split(/[:(.|]/)[0]).join(' ');
    const bare = head.replace(LEADING, '');
    if (asked && startsAsked(head)) score += series && !whole ? 2 : (head === asked ? 6 : bare === asked ? 5 : 2) + (whole ? 1 : 0);
    if (`${b.author || ''} ${b.title || ''}`.toLocaleLowerCase('es').split(/[^\p{L}\p{N}]+/u).some(w => rawWords.includes(w) && w.length >= 3)) score += 1;
    return score;
  };
  const nearWord = (a, w, max) => {
    if (Math.abs(a.length - w.length) > max) return false;
    let prev = Array.from({length: w.length + 1}, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i];
      for (let j = 1; j <= w.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === w[j - 1] ? 0 : 1));
      prev = cur;
    }
    return prev[w.length] <= max;
  };
  const fuzzyMax = term => term.length >= 7 ? 2 : term.length >= 4 ? 1 : 0;
  // Palabra entera parecida antes que principio parecido: «hobit» trae «hobbit», no «habitamos» (24/12).
  let fuzzyStart = false;
  const nearTerm = (term, w, max) => nearWord(term, w, max) || (fuzzyStart && w.length > term.length && nearWord(term, w.slice(0, term.length), max));
  const fuzzyTerm = (b, term) => {
    const max = fuzzyMax(term);
    if (searchOf(b).includes(term)) return true;
    return Boolean(max) && fieldWords(b).some(words => words.some(w => nearTerm(term, w, max)));
  };
  let fuzzy = false;
  const termOk = (b, term) => (fuzzy ? fuzzyTerm(b, term) : searchOf(b).includes(term)) || (compact(term) && compact(searchOf(b)).includes(compact(term)));
  const baseMatch = b => {
    const {lower, upper} = bounds(b);
    return reglas.coverOk(b, v) && terms.every(term => termOk(b, term)) && reglas.inView(b, v, today) && (!v.paginas || v.paginas === rangeOf(b)) && (!v.novedad || isNew(b.published, v.novedad)) && (!v.desde || (upper && upper >= v.desde)) && (!v.hasta || (lower && lower <= v.hasta)) && ratingOk(b) && priceOk(b) && (!v.descuento || matchingOffers(b).length > 0);
  };
  const facetValues = (b, k) => k === 'formato' ? formatsOf(b) : new Set(k === 'grupo' ? reglas.groups(b) : cats(b));
  const facetMatch = (b, k) => {
    const chosen = pick(v[k]);
    if (!chosen.length) return true;
    if (k === 'grupo') return chosen.some(x => reglas.groups(b).includes(x));
    if (k === 'formato') { const formats = formatsOf(b); return chosen.some(x => formats.has(x)); }
    const c = cats(b); return chosen.some(x => c.includes(x));
  };

  const nullable = (x, y, desc = false) => x == null ? (y == null ? 0 : 1) : y == null ? -1 : desc ? y - x : x - y;
  const dateOf = b => b.published || b.publishedMonth || b.year ? Date.parse(b.published || (b.publishedMonth ? b.publishedMonth + '-01' : b.year + '-01-01')) : null;
  const orden = v.orden || 'editorial';
  const compare = (a, b) => {
    if (orden === 'editorial' && v.estado === 'novedades') return (inWeek(b.published) ? b.published : '').localeCompare(inWeek(a.published) ? a.published : '') || nullable(dateOf(a), dateOf(b), true);
    if (orden === 'editorial' && v.valoracion) return nullable(ratingFor(a.bookId), ratingFor(b.bookId)) || nullable(dateOf(a), dateOf(b), true);
    if (orden === 'editorial' && v.estado === 'proximos') return nullable(dateOf(a), dateOf(b));
    switch (orden) {
      case 'editorial': case 'fecha_desc': case 'fecha_asc': return nullable(dateOf(a), dateOf(b), orden !== 'fecha_asc');
      case 'paginas_asc': case 'paginas_desc': return nullable(Number(a.pages) || null, Number(b.pages) || null, orden === 'paginas_desc');
      case 'precio_tapa-dura': case 'precio_tapa-blanda': case 'precio_ebook': case 'precio_audiolibro': { const format = [orden.slice(7)]; return nullable(priceOf(a, format), priceOf(b, format)); }
      case 'ventas': return nullable(rankFor(a.bookId), rankFor(b.bookId)) || nullable(dateOf(a), dateOf(b), true);
      case 'valoracion_desc': return nullable(ratingFor(a.bookId), ratingFor(b.bookId), true) || nullable(dateOf(a), dateOf(b), true);
      default: return 0;
    }
  };

  const original = new Map(libros.map((b, i) => [b, i]));
  const perFormat = !v.precio_formato && Boolean(v.descuento || v.precio_min || v.precio_max);
  let found, counts;
  const run = () => {
  found = [];
  counts = new Map(FACETS.map(k => [k, new Map()]));
  for (const b of libros) {
    const failing = FACETS.filter(k => !facetMatch(b, k));
    // Formato: con ofertas/precio sin formato fijado, cada formato se cuenta con SU oferta/precio (por edición).
    if (!failing.filter(k => k !== 'formato').length) {
      for (const x of facetValues(b, 'formato')) {
        const base = perFormat ? (() => { const old = v; v = {...v, formato: [x]}; try { return baseMatch(b); } finally { v = old; } })() : baseMatch(b);
        if (base) { const c = counts.get('formato'); c.set(x, (c.get(x) || 0) + 1); }
      }
    }
    if (!baseMatch(b)) continue;
    if (!failing.length) found.push(b);
    if (failing.length > 1 || !facetMatch(b, 'formato')) continue;
    for (const k of failing.length ? failing : FACETS.filter(f => f !== 'formato')) { const c = counts.get(k); for (const x of facetValues(b, k)) c.set(x, (c.get(x) || 0) + 1); }
  }
  };
  run();
  const similar = ok => {
    fuzzy = true;
    for (fuzzyStart of [false, true]) { run(); if (ok()) return; }
    fuzzy = false; run();
  };
  // Erratas: solo si lo exacto no encuentra nada y alguna palabra tiene 4 letras o más; si tampoco hay parecidos, se queda lo exacto.
  if (!found.length && v.q && terms.some(term => term.length >= 4)) similar(() => found.length);
  // Lo exacto solo casa pegando palabras (ninguna palabra puntúa): mandan las erratas si traen una palabra parecida de verdad.
  else if (v.q && terms.some(term => term.length >= 4) && terms.some(term => /\p{L}/u.test(term)) && !found.some(b => relevance(b) > 0)) similar(() => found.some(b => relevance(b) > 0));
  // Orden por precio de un formato: solo los libros con precio en ese formato (#2617); las casillas cuentan sin este corte.
  if (reglas.priceSortFormat(v)) found = found.filter(b => reglas.pricedForSort(b, v));
  const byRelevance = Boolean(v.q) && orden === 'editorial';
  series = Boolean(byRelevance && askedText) && found.filter(b => startsAsked(wordsOf(b.title || '').join(' '))).length >= 10;
  const score = byRelevance ? new Map(found.map(b => [b, relevance(b)])) : null;
  // Mismo desempate que el motor (assets/reading-catalogue.js, #2238): ante un empate, los libros con portada real antes que los de
  // portada provisional (data-no-cover), y después el orden de hidratación. tests/test_catalogue_oracle_desempate.py lo vigila.
  const sinPortada = b => ('noCover' in b ? 1 : 0);
  found.sort((a, b) => (score ? score.get(b) - score.get(a) : 0) || compare(a, b) || (sinPortada(a) - sinPortada(b)) || original.get(a) - original.get(b));
  return {
    ids: found.map(b => b.bookId),
    total: found.length,
    facetas: Object.fromEntries(FACETS.map(k => [k, Object.fromEntries([...counts.get(k)].sort())])),
  };
}
