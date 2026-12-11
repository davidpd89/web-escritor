/* Static books and purchase links work without JS; optional market data expires. */
'use strict';
// Barra de compra fija en móvil (ficha de libro): aparece al pasar el botón principal hacia arriba y se esconde
// cuando vuelve a verse o cuando asoma el pie. Es una copia del enlace (mismo destino y rel), sin estado propio.
(() => {
  // Barra de compra fija en móvil: copia del botón principal de la ficha (mismo enlace y etiqueta) que aparece
  // cuando ese botón ya quedó por encima de la pantalla y desaparece con el pie, con un campo de texto activo
  // (teclado virtual), con un diálogo abierto o si la ventana es muy baja (CSS, max-height:420px).
  const main = document.querySelector('.catalogue-book-heading + a.catalogue-buy-link');
  if (!main || !('IntersectionObserver' in window) || !window.matchMedia) return;
  const mobile = matchMedia('(max-width: 699px)');
  const bar = document.createElement('div');
  bar.className = 'catalogue-buybar';
  bar.hidden = true;
  const link = main.cloneNode(true);
  for (const el of [link, ...link.querySelectorAll('[id]')]) el.removeAttribute('id');
  link.classList.add('catalogue-buybar__link');
  link.dataset.gc = 'amazon-barra-ficha';
  bar.append(link);
  document.body.append(bar);
  const root = document.documentElement;
  let past = false;
  let footer = false;
  let typing = false;
  const field = (el) => el && el.matches && el.matches('input:not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio]),textarea,select,[contenteditable=""],[contenteditable=true]');
  const keyboard = () => window.visualViewport ? (innerHeight - visualViewport.height) > 150 : false;
  // Con zoom de pellizco la barra fija tapa media pantalla (y en iOS se descoloca): se oculta.
  const zoomed = () => (window.visualViewport?.scale ?? 1) > 1.05;
  const sync = () => {
    const show = mobile.matches && past && !footer && !typing && !keyboard() && !zoomed() && !document.querySelector('dialog[open]');
    // Si la copia tenía el foco y se esconde, el foco pasa al botón original en vez de perderse.
    if (!show && bar.contains(document.activeElement)) main.focus({ preventScroll: true });
    bar.hidden = !show;
    root.classList.toggle('catalogue-buybar-on', show);
  };
  // Por posición, no por IntersectionObserver: un salto de scroll (restaurar al volver de Amazon, un ancla, un
  // gesto rápido en pantalla baja) que pasa de «botón debajo» a «botón encima» sin cruzarlo no dispara el observador.
  let frame = 0;
  const measure = () => { frame = 0; past = main.getBoundingClientRect().bottom < 0; sync(); };
  const onScroll = () => { if (!frame) frame = requestAnimationFrame(measure); };
  addEventListener('scroll', onScroll, { passive: true });
  addEventListener('pageshow', onScroll);
  measure();
  const foot = document.querySelector('footer');
  if (foot) new IntersectionObserver(([e]) => { footer = e.isIntersecting; sync(); }).observe(foot);
  if ('ResizeObserver' in window) {
    new ResizeObserver(() => {
      if (bar.offsetHeight) root.style.setProperty('--buybar-h', bar.offsetHeight + 'px');
    }).observe(bar);
  }
  document.addEventListener('focusin', (e) => { typing = field(e.target); sync(); });
  document.addEventListener('focusout', () => { typing = false; sync(); });
  window.visualViewport?.addEventListener('resize', sync);
  mobile.addEventListener?.('change', sync);
  new MutationObserver(sync).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['open'] });
})();
// Caja «Ir a la página» del paginador estático (todas las páginas del listado, también /pagina/N/ sin filtros).
(() => {
  for (const jump of document.querySelectorAll('form[data-catalogue-jump]')) {
    jump.hidden = false;
    jump.addEventListener('submit', event => {
      event.preventDefault();
      const input = jump.querySelector('input'), raw = input.value.trim();
      const page = /^\d+$/.test(raw) ? Math.max(1, Math.min(Number(input.max) || 1, Number(raw))) : 1;
      const base = jump.closest('[data-catalogue-base]')?.dataset.catalogueBase || jump.dataset.catalogueBase || '/recomendaciones/';
      location.assign(page === 1 ? base : `${base.replace(/\/$/, '')}/pagina/${page}/`);
    });
  }
})();
// Vigencia de los descuentos en todas las páginas que pintan precios (también /pagina/N/, sin motor de filtros).
// «formato:%» o insignia sin fecha = reconfirmada en el último barrido; «formato:%:fecha» o data-offer-checked = su fecha.
// La fecha del último barrido no va en cada ficha (reescribía miles de HTML al día): sale de ofertas-estado.json,
// leído una vez por documento, así una pestaña o una copia vieja no hereda la fecha de un barrido posterior.
// Las insignias están ocultas por CSS (sin mover nada) hasta que esto confirma que siguen vigentes.
const readingOffers = (() => {
  const MAX_DAYS = 3, listeners = [];
  const madrid = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' });
  // pending: el estado aún no ha llegado; mientras tanto no se recorta la página ni se borra el descuento pedido.
  const api = { checked: null, pending: true };
  api.current = own => { const d = own || api.checked; return /^\d{4}-\d{2}-\d{2}$/.test(d || '') && (Date.parse(madrid.format(new Date())) - Date.parse(d)) / 864e5 <= MAX_DAYS; };
  api.prune = (scope = document) => { for (const badge of scope.querySelectorAll('.catalogue-format__off')) badge.classList.toggle('is-current', api.current(badge.dataset.offerChecked)); };
  api.onChange = fn => listeners.push(fn);
  const refresh = () => { api.prune(); for (const fn of listeners) fn(); };
  api.prune();
  fetch('/recomendaciones/ofertas-estado.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).then(p => { if (p?.schema_version === 1 && /^\d{4}-\d{2}-\d{2}$/.test(p.comprobado || '')) { api.checked = p.comprobado; } }).catch(() => {}).finally(() => { api.pending = false; refresh(); });
  window.addEventListener('pageshow', refresh); document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); }); setInterval(() => { if (!document.hidden) refresh(); }, 60000);
  return api;
})();
(async () => {
  const root = document.querySelector('[data-reading-catalogue]');
  if (!root) return;
  if (root.dataset.emotionRoutes && new URLSearchParams(location.hash.slice(1)).has('emocion')) {
    const params = new URLSearchParams(location.hash.slice(1)), chosen = params.get('emocion');
    params.delete('emocion');
    if ([...params.keys()].length) history.replaceState(history.state, '', location.pathname + location.search + '#' + params);
    else {
      let routes = {};
      try { routes = JSON.parse(root.dataset.emotionRoutes) || {}; } catch { /* sin mapa: índice de emociones */ }
      const to = Object.hasOwn(routes, chosen) ? routes[chosen] : '';
      location.replace(/^\/recomendaciones\/emociones\/[a-z0-9-]*\/?$/.test(to) ? to : '/recomendaciones/emociones/');
      return;
    }
  }
  const quizPage = root.hasAttribute('data-quiz-page');
  // Mismo motor para libros y autores: rutas, sustantivo y datos de mercado salen del HTML.
  const BASE = /^\/[a-z0-9/-]*\/$/.test(root.dataset.catalogueBase || '') ? root.dataset.catalogueBase : '/recomendaciones/';
  const NOUN = [root.dataset.nounOne || 'libro', root.dataset.nounMany || 'libros'];
  // Separador de miles con punto desde 5 cifras (norma RAE: 9999 sin punto, 10.000 con él).
  const miles = n => n >= 10000 ? String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.') : String(n);
  const noun = n => miles(n) + ' ' + (n === 1 ? NOUN[0] : NOUN[1]);
  // Small, linked static pages remain usable without JS. Enhance the hub only
  // after every page of this exact catalogue snapshot has been loaded.
  const staticNav = root.querySelector('[data-catalogue-static-pagination]');
  // El paginador estático solo enlaza una ventana de páginas; el total va en data-catalogue-page-count.
  const pageCount = Number.parseInt(staticNav?.dataset.cataloguePageCount || '', 10);
  const continuation = pageCount > 1
    ? Array.from({length: pageCount - 1}, (_, i) => ({href: `${BASE.slice(0, -1)}/pagina/${i + 2}/`}))
    : [...new Map([...(staticNav?.querySelectorAll('a[data-catalogue-page]') || [])].map(a => [a.href, a])).values()];
  // El catálogo completo (todas las páginas) se descarga e indexa al primer uso de filtros, buscador o test, o al
  // cargar con un estado en la URL (#…). Antes, la primera página ya lleva novedad, valoraciones y precios del día.
  const lazyCards = new WeakMap();
  const hydrate = async () => {
    const localCards = [...root.querySelectorAll('[data-catalogue-book]')];
    // Páginas en paralelo y con un reintento: en serie, un móvil tardaba ~10 s en poder filtrar.
    // Sin DOMParser: analizar 23 páginas completas costaba ~3 s de CPU en un móvil al primer clic. Se cortan las fichas
    // del texto y cada una queda como <li> vacío con sus data-* (bastan para filtrar, contar y ordenar); su contenido
    // se crea al mostrarse (materialize). El generador escapa <, >, & y comillas en los atributos (html.escape).
    const MARK = '<li data-catalogue-book';
    const decode = s => s.replace(/&(?:#x([0-9a-f]+)|#(\d+)|(amp|lt|gt|quot|apos));/gi, (m, hex, dec, name) => hex ? String.fromCodePoint(parseInt(hex, 16)) : dec ? String.fromCodePoint(Number(dec)) : ({amp: '&', lt: '<', gt: '>', quot: '"', apos: "'"})[name.toLowerCase()]);
    const splitCards = text => {
      const start = text.indexOf(' data-catalogue-grid>'), nav = text.indexOf('data-catalogue-static-pagination', start), end = text.lastIndexOf('</ul>', nav);
      if (start < 0 || nav < 0 || end < start) throw new Error('Invalid catalogue page');
      const out = [];
      for (let at = text.indexOf(MARK, start); at >= 0 && at < end;) {
        const next = text.indexOf(MARK, at + MARK.length), stop = next >= 0 && next < end ? next : end;
        const chunk = text.slice(at, stop).trimEnd(), close = chunk.indexOf('>');
        if (close < 0 || !chunk.endsWith('</li>')) throw new Error('Invalid catalogue page');
        const attrs = [...chunk.slice(3, close).matchAll(/([a-z][a-z0-9-]*)(?:="([^"]*)")?/g)].map(m => [m[1], decode(m[2] || '')]);
        out.push({attrs, html: chunk.slice(close + 1, -5)});
        at = stop === end ? -1 : stop;
      }
      return out;
    };
    const readPage = async (link, attempt = 0) => {
      const url = new URL(link.href, location.href);
      if (url.origin !== location.origin || !(url.pathname.startsWith(BASE + 'pagina/') && /^[1-9]\d*\/$/.test(url.pathname.slice(BASE.length + 7))) || url.search || url.hash) throw new Error('Invalid catalogue page');
      try {
        const response = await fetch(url.href, { cache: 'no-cache', signal: AbortSignal.timeout(30000) });
        if (!response.ok || !response.headers.get('content-type')?.includes('text/html')) throw new Error('Catalogue unavailable');
        const text = await response.text();
        const canonical = new URL(url.pathname, document.querySelector('link[rel=canonical]').href).href;
        const version = text.match(/data-catalogue-version="([^"]*)"/)?.[1];
        if (decode(text.match(/<link rel="canonical" href="([^"]*)"/)?.[1] || '') !== canonical) throw new Error('Invalid catalogue page');
        return { version, cards: splitCards(text) };
      } catch (error) {
        if (attempt || error.message === 'Invalid catalogue page') throw error;
        return readPage(link, 1);
      }
    };
    try {
      const pages = await Promise.all(continuation.map(link => readPage(link)));
      if (pages.some(page => page.version !== root.dataset.catalogueVersion)) {
        // Tras cada publicación, el navegador puede servir esta página desde su caché (10 min en Pages)
        // y las demás ya nuevas: se recarga una vez, revalidando, en vez de dejar el catálogo sin filtros.
        const target = String(pages.find(page => page.version !== root.dataset.catalogueVersion).version);
        let retry = false;
        try { retry = sessionStorage.getItem('catalogue-reload') !== target; sessionStorage.setItem('catalogue-reload', target); } catch { /* sin almacenamiento: no se recarga */ }
        // Tras recargar sigue la descarga sin esperar otro gesto: el lector ya había empezado a filtrar.
        // Lo marcado antes de recargar viaja en el hash: sin él, el primer filtro se perdía y había que repetirlo.
        if (retry) { try { sessionStorage.setItem('catalogue-hydrate', '1'); } catch { /* opcional */ } if (!location.hash.slice(1)) { const pending = stateHash(values()); if (pending.size) history.replaceState(null, '', location.pathname + '#' + pending); } location.reload(); return false; }
        throw new Error('Catalogue changed');
      }
      try { sessionStorage.removeItem('catalogue-reload'); } catch { /* opcional */ }
      const parts = pages.flatMap(page => page.cards).map(({attrs, html}) => {
        const card = document.createElement('li');
        for (const [name, value] of attrs) card.setAttribute(name, value);
        lazyCards.set(card, html);
        return card;
      });
      const original = [...root.querySelectorAll('[data-catalogue-book]')];
      const ids = new Set([...original, ...parts].map(card => card.dataset.bookId));
      if (ids.has(undefined) || ids.size !== original.length + parts.length || ids.size !== Number(root.dataset.catalogueTotal)) throw new Error('Incomplete catalogue');
      const fragment = document.createDocumentFragment();
      for (const card of parts) { card.hidden = true; fragment.append(card); }
      root.querySelector('[data-catalogue-grid]').append(fragment);
      // Solo con el catálogo completo se pasa a la paginación de 24: si falla, sigue la página estática entera.
      localCards.slice(24).forEach(card => { card.hidden = true; });
    } catch {
      localCards.forEach(card => { card.hidden = false; });
      const count = root.querySelector('[data-catalogue-count]');
      if (count) count.textContent = 'No se pudo preparar la búsqueda completa. Puedes recorrer las páginas del catálogo.';
      return false;
    }
    if (staticNav) { staticNav.hidden = true; staticNav.classList.remove('catalogue-pagination'); }
    return true;
  };
  if (!continuation.length && staticNav) { staticNav.hidden = true; staticNav.classList.remove('catalogue-pagination'); }
  const FACET_SEARCH_FROM = 8; // opciones a partir de las cuales el filtro lleva buscador propio
  const FACET_LIMIT = 6; // opciones a la vista por filtro; igual que FACET_LIMIT en build-reading-catalogue.py
  const normalize = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es').replace(/,/g, ' ').replace(/\s+/g, ' ').trim();
  // Solo los ISBN-13 completos admiten separadores y prefijos de presentación.
  const searchQuery = s => {
    const candidate = s.trim().replace(/^ISBN(?:-13)?\s*:?\s*/i, '');
    if (/^97[89](?:[\s-]*\d){10}$/.test(candidate)) return candidate.replace(/[\s-]/g, '');
    // Un trozo de ISBN con guiones («978-84-01») busca como sus cifras seguidas.
    return normalize(s).split(' ').map(w => /^97[89](?:-?\d)+-?$/.test(w) ? w.replace(/-/g, '') : w).join(' ');
  };
  const form = root.querySelector('[data-catalogue-filters]');
  let cards, searchIndex, originalOrder, hasDiscounts;
  const indexCards = () => {
    cards = [...root.querySelectorAll('[data-catalogue-book]')];
    // Reuse full title, authors and ISBN. Support cached HTML with data-search.
    searchIndex = new Map(cards.map(card => [card, normalize(card.dataset.search || `${card.dataset.title} ${card.dataset.author} ${card.dataset.isbn || card.querySelector('[data-isbn]')?.dataset.isbn || ''}`)]));
    originalOrder = new Map(cards.map((card, i) => [card, i]));
    hasDiscounts = cards.some(card => card.dataset.formatDiscounts);
  };
  indexCards();
  const fields = form ? [...form.elements].filter(f => f.dataset.filter) : [];
  // Filtros con varias opciones a la vez (OR dentro de cada uno, AND entre ellos), como casillas.
  // Solo filtros de fuente fiable (David, 08/11): temática, temporada y contenido eran reglas propias.
  const boxes = form ? [...form.querySelectorAll('input[data-facet]')] : [];
  const KNOWN_FACETS = ['grupo', 'genero', 'edad', 'formato'], pageFacets = new Set(boxes.map(b => b.dataset.facet));
  const FACETS = [...KNOWN_FACETS.filter(k => pageFacets.has(k) || !boxes.length), ...[...pageFacets].filter(k => !KNOWN_FACETS.includes(k))];
  // Formulario enviado sin JS o antes de cargar (?q=el+camino&…): se pasa al hash, que es lo que leen la hidratación y
  // restore. Antes la página recargaba con ?q= y no buscaba nada.
  if (form && location.search) {
    const query = new URLSearchParams(location.search), names = new Set([...fields.map(f => f.dataset.filter), ...FACETS]);
    if ([...query.keys()].some(k => names.has(k))) {
      const keep = new URLSearchParams(), hash = new URLSearchParams();
      for (const [k, value] of query) {
        if (!names.has(k)) keep.append(k, value);
        else if (value && !(k === 'orden' && value === 'editorial')) hash.append(k, value);
      }
      history.replaceState(null, '', location.pathname + (keep.size ? '?' + keep : '') + (hash.size ? '#' + hash : location.hash));
    }
  }
  const FIXED_ORDER = ['grupo', 'edad', 'formato'];
  const pick = x => Array.isArray(x) ? x : x ? [x] : [];
  let market = { offers: [], ratings: [], sales_ranks: [] };
  let currentPage = 1;
  let refineStatusTimer = 0;
  let refineFrozen = false;  // cajón móvil abierto: la URL no cambia hasta confirmar («Ver») o cancelar
  let pushNext = false;  // paginar crea entrada de historial (Atrás vuelve a la página anterior); filtrar la reemplaza
  const pageSize = 24;
  let offersIndex = new Map(), ratingsIndex = new Map(), ranksIndex = new Map();
  const stamp = s => typeof s === 'string' && /T.*(?:Z|[+-]\d\d:\d\d)$/.test(s) ? Date.parse(s) : NaN;
  const fresh = (e, hours) => { const start = stamp(e.actualizado_en), end = stamp(e.caduca_en), now = Date.now(); return Number.isFinite(start) && Number.isFinite(end) && start <= now && end > now && end > start && end - start <= hours * 3600000 && now - start <= hours * 3600000; };
  const safeURL = (raw, hosts, path) => { try { const u = new URL(raw); return u.protocol === 'https:' && !u.username && !u.password && !u.port && hosts.includes(u.hostname) && path.test(u.pathname) ? u : null; } catch { return null; } };
  const validOffer = o => { const u = safeURL(o.url, ['amazon.es', 'www.amazon.es'], /\/(?:dp|gp\/product)\/[A-Z0-9]{10}(?:\/|$)/); return fresh(o, 24) && o.moneda === 'EUR' && o.tipo === 'compra' && ['tapa-blanda', 'tapa-dura', 'ebook', 'audiolibro'].includes(o.formato) && Number.isSafeInteger(o.precio_centimos) && o.precio_centimos > 0 && o.precio_centimos < 100000000 && u && /^[A-Za-z0-9-]+$/.test(u.searchParams.get('tag') || ''); };
  // Puesto en Libros de Amazon.es; renderMarket revalida la caducidad cada minuto.
  const validRank = r => fresh(r, 216) && r.fuente === 'amazon_es_books' && Number.isSafeInteger(r.posicion) && r.posicion > 0 && r.posicion < 1e8;
  const rankFor = id => ranksIndex.get(id)?.posicion ?? null;
  const ratingSource = r => ['google_books', 'hardcover', 'amazon'].includes(r.fuente) ? r.fuente : !r.fuente || r.fuente === 'goodreads' ? 'goodreads' : null;
  const ratingLabel = r => ({google_books: 'Google Books', hardcover: 'Hardcover', amazon: 'Amazon'})[ratingSource(r)] || 'Goodreads';
  const validRating = r => {
    if (!fresh(r, 720) || !Number.isFinite(r.puntuacion) || r.puntuacion < 1 || r.puntuacion > 5 || !Number.isSafeInteger(r.numero_valoraciones) || r.numero_valoraciones < 5) return false; // una sola valoración no es una referencia
    const source = ratingSource(r);
    if (source === 'goodreads') return Boolean(safeURL(r.url, ['www.goodreads.com', 'goodreads.com'], /^\/book\/show\/\d/));
    if (source === 'google_books') { const link = safeURL(r.url, ['books.google.com'], /^\/books$/); return Boolean(link && /^[A-Za-z0-9_-]{1,150}$/.test(link.searchParams.get('id') || '')); }
    if (source === 'hardcover') return Boolean(safeURL(r.url, ['hardcover.app', 'www.hardcover.app'], /^\/books\/[a-z0-9]+(?:-[a-z0-9]+)*$/));
    if (source === 'amazon') return Boolean(safeURL(r.url, ['www.amazon.es', 'amazon.es'], /^\/dp\/[A-Z0-9]{10}$/));
    return false;
  };
  // Muestra de 1–4 valoraciones con fuente y vigencia válidas: existe, pero no es una nota fiable.
  const thinRating = r => Number.isSafeInteger(r.numero_valoraciones) && r.numero_valoraciones >= 1 && r.numero_valoraciones < 5 && validRating({...r, numero_valoraciones: 5});
  const discount = o => Number.isSafeInteger(o.precio_referencia_centimos) && o.precio_referencia_centimos > o.precio_centimos ? Math.round((o.precio_referencia_centimos - o.precio_centimos) / o.precio_referencia_centimos * 100) : 0;
  // Index entries are validated by renderMarket. Recheck expiry on interaction,
  // without reparsing the same URLs for every card and quiz option.
  const offersFor = id => (offersIndex.get(id) || []).filter(o => fresh(o, 24));
  const ratingFor = id => (ratingsIndex.get(id) || []).find(r => fresh(r, 720));
  const madridDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' });
  let dateMinute = -1, dateValue;
  const today = () => {
    const minute = Math.floor(Date.now() / 60000);
    if (minute !== dateMinute) { dateMinute = minute; dateValue = madridDate.format(new Date()); }
    return dateValue;
  };
  const exactDay = s => { if (!/^\d{4}-\d{2}-\d{2}$/.test(s || '')) return NaN; const t = Date.parse(s + 'T00:00:00Z'); return Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === s ? t : NaN; };
  const ageDays = s => (Date.parse(today() + 'T00:00:00Z') - exactDay(s)) / 86400000;
  const isNew = (s, window) => { const days = ageDays(s); return window === 'proximamente' ? days < 0 : days >= 0 && (window === '15' ? days < 15 : days <= Number(window)); };
  function renderNovelty(scope = root) {
    for (const label of scope.querySelectorAll('[data-release-label]')) {
      const fresh = isNew(label.dataset.releaseLabel, '30'),  // contrato: «Novedad» un mes (NOVELTY_DAYS)
      upcoming = !fresh && isNew(label.dataset.releaseLabel, 'proximamente');
      const text = fresh ? 'Novedad' : upcoming ? 'Pr\u00f3ximamente' : '';
      const estado = fresh ? 'novedad' : upcoming ? 'proximo' : '';  // color propio para lo que a\u00fan no ha salido
      if (label.dataset.estado !== estado) label.dataset.estado = estado;
      if (label.dataset.releaseFallback !== undefined) {
        const shown = text || label.dataset.releaseFallback;
        if (label.textContent !== shown) label.textContent = shown;
        label.classList.toggle('catalogue-novelty', fresh || upcoming);
      } else { if (label.textContent !== text) label.textContent = text; if (label.hidden !== !text) label.hidden = !text; }
    }
  }
  // Estado de los filtros en forma de hash (#q=…&grupo=novela): lo comparten apply, la recarga por versión y ?q=.
  function stateHash(v) {
    const hash = new URLSearchParams(Object.entries(v).filter(([k, value]) => !FACETS.includes(k) && value && !(k === 'orden' && value === 'editorial')));
    for (const k of FACETS) for (const x of v[k]) hash.append(k, x);
    return hash;
  }
  // Precio tecleado a mano (D6, 10/12): «12», «12,5» o «12.50». Lo demás no filtra y se avisa en rojo junto al campo.
  const PRICE_RE = /^[0-9]{1,6}([.,][0-9]{1,2})?$/, PRICE_KEYS = ['precio_min', 'precio_max'];
  const fieldValue = f => { const raw = f.disabled ? '' : f.value.trim(); return PRICE_KEYS.includes(f.dataset.filter) ? (PRICE_RE.test(raw) ? raw.replace(',', '.') : '') : raw; };
  const markPrices = () => {
    let bad = false;
    for (const f of fields) if (PRICE_KEYS.includes(f.dataset.filter)) { const raw = f.value.trim(), wrong = raw !== '' && !PRICE_RE.test(raw); bad ||= wrong; if (wrong) f.setAttribute('aria-invalid', 'true'); else f.removeAttribute('aria-invalid'); }
    const note = form?.querySelector('[data-price-error]'); if (note) note.hidden = !bad;
  };
  const values = () => ({...Object.fromEntries(fields.map(f => [f.dataset.filter, fieldValue(f)])),...Object.fromEntries(FACETS.map(k => [k, boxes.filter(b => b.dataset.facet === k && b.checked).map(b => b.value)]))});
  const formatDiscounts = card => (card.dataset.formatDiscounts || '').split(' ').filter(Boolean).map(x => x.split(':')).filter(([, , checked]) => readingOffers.current(checked)).map(([formato, pct]) => ({formato, pct: Number(pct)}));
  // Caché por versión de mercado (renderMarket la invalida): recalcular en cada clic disparaba el INP.
  let memo = new Map();
  const memoFor = card => { let m = memo.get(card); if (!m) memo.set(card, m = {}); return m; };
  const cardCategories = card => { const m = memoFor(card); return m.cats || (m.cats = (card.dataset.categories || '').split(' ')); };
  const cardGroups = card => { const m = memoFor(card); return m.groups || (m.groups = (card.dataset.group || '').split(' ')); };
  // Autores: data-dates con las fechas de sus libros; «publicados» y «próximos» se deciden con la fecha de hoy.
  const cardDates = card => { const m = memoFor(card); return m.dates || (m.dates = (card.dataset.dates || '').split(/\s+/).filter(d => Number.isFinite(exactDay(d))).sort()); };
  const hasReleased = card => card.dataset.dates === undefined ? released(lowerOf(card)) : !cardDates(card).length || cardDates(card).some(d => d <= today());
  const hasUpcoming = card => card.dataset.dates === undefined ? !released(lowerOf(card)) : cardDates(card).some(d => d > today());
  // «Novedades · 7 días»: fecha exacta (día) entre hoy-6 y hoy en Madrid; mes o año sueltos no cuentan.
  const inWeek = s => { const days = ageDays(s); return days >= 0 && days < 7; };  // hoy y los seis días anteriores (Madrid)
  const isFresh = card => card.dataset.dates === undefined ? inWeek(card.dataset.published) : cardDates(card).some(inWeek);
  // Vista efectiva: vacío = «Ya publicados», salvo con búsqueda, que mira todo. Filtro, pestañas y orden usan esta misma regla.
  const effectiveView = v => v.estado || (v.q && v.q.trim() ? 'todos' : 'publicados');
  const estadoOk = (card, v) => { const view = effectiveView(v); return view === 'todos' || (view === 'novedades' ? isFresh(card) : view === 'proximos' ? hasUpcoming(card) : hasReleased(card)); };
  // En Novedades manda la edición que cae en la semana (una reedición de bolsillo de hoy va arriba, no por su tapa dura de septiembre).
  const freshDate = card => (card.dataset.dates === undefined ? [card.dataset.published || ''] : cardDates(card)).filter(inWeek).sort().pop() || '';
  const cardFormats = card => { const m = memoFor(card); return m.formats || (m.formats = new Set([...(card.dataset.formats || '').split(' '), ...offersFor(card.dataset.bookId).map(o => o.formato)])); };
  // Las fichas que trae la hidratación pasan también por la vigencia (readingOffers poda el documento inicial).
  const pruneOffers = readingOffers.prune;
  const matchingOffers = (card, v) => [...offersFor(card.dataset.bookId).map(o => ({formato: o.formato, pct: discount(o)})), ...formatDiscounts(card)].filter(o => (!priceFormats(v).length || priceFormats(v).includes(o.formato)) && (!v.descuento || o.pct >= Number(v.descuento)));
  // Por defecto, solo publicados; los próximos se piden o se buscan.
  const released = (lower) => !lower || lower <= today();
  const ratingOk = (card, v) => { if (!v.valoracion) return true; const r = ratingFor(card.dataset.bookId)?.puntuacion; return r != null && (v.valoracion === 'menos-3' ? r < 3 : r >= Number(v.valoracion)); };
  // Precio por formato («ebook:999»): nunca se mezcla Kindle con papel.
  const formatPrices = card => new Map((card.dataset.formatPrices || '').split(' ').filter(Boolean).map(x => x.split(':')).map(([f, c]) => [f, Number(c)]));
  // Formato: el del precio, si no los de «Formato», si no cualquiera.
  const priceFormats = v => v.precio_formato ? [v.precio_formato] : pick(v.formato);
  const priceOf = (card, formats) => { const prices = [...formatPrices(card)].filter(([f]) => !formats.length || formats.includes(f)).map(([, c]) => c); return prices.length ? Math.min(...prices) : null; };
  const priceOk = (card, v) => {
    if (!v.precio_min && !v.precio_max) return true;
    const min = v.precio_min ? Math.round(Number(v.precio_min) * 100) : 0, max = v.precio_max ? Math.round(Number(v.precio_max) * 100) : Infinity, formats = priceFormats(v);
    return [...formatPrices(card)].some(([f, c]) => (!formats.length || formats.includes(f)) && c >= min && c <= max);
  };
  function renderRatingBoxes(scope) {
    for (const box of scope.querySelectorAll('[data-rating-book]')) {
      if (box.dataset.ratingDone) continue;
      box.dataset.ratingDone = 'true';
      const isbn = /^\d{13}$/.test(box.dataset.isbn || '') && box.dataset.isbn;
      box.replaceChildren(); box.hidden = Boolean(box.closest('[data-catalogue-book]')) || !isbn;
      if (box.hidden) continue;
      const ref = document.createElement('a'); ref.target = '_blank'; ref.rel = 'noopener noreferrer'; ref.className = 'catalogue-rating__ref';
      ref.href = 'https://www.goodreads.com/book/isbn/' + isbn; ref.dataset.ratingState = 'unavailable'; ref.textContent = 'Goodreads · ver opiniones';
      box.append(ref);
    }
  }
  // Contenido de una ficha traída por la hidratación, la primera vez que se muestra.
  const materialize = card => {
    const html = lazyCards.get(card);
    if (html === undefined) return;
    lazyCards.delete(card); card.innerHTML = html;
    pruneOffers(card); renderNovelty(card); renderRatingBoxes(card);
  };
  const ratingKeys = new WeakMap();
  function renderMarket() {
    offersIndex = new Map(); ratingsIndex = new Map(); ranksIndex = new Map(); memo = new Map();
    for (const r of market.sales_ranks.filter(validRank)) if (!ranksIndex.has(r.libro_id) || ranksIndex.get(r.libro_id).posicion > r.posicion) ranksIndex.set(r.libro_id, r);
    for (const offer of market.offers.filter(validOffer)) {
      if (!offersIndex.has(offer.libro_id)) offersIndex.set(offer.libro_id, []);
      offersIndex.get(offer.libro_id).push(offer);
    }
    const priority = {goodreads: 0, amazon: 1, hardcover: 2, google_books: 3};
    for (const rating of market.ratings.filter(validRating).sort((a, b) => priority[ratingSource(a)] - priority[ratingSource(b)])) {
      if (!ratingsIndex.has(rating.libro_id)) ratingsIndex.set(rating.libro_id, []);
      ratingsIndex.get(rating.libro_id).push(rating);
    }
    // La Creators API no da valoraciones: sin nota en ningún sitio; la ficha enlaza a Goodreads por ISBN (David, 08/11).
    renderRatingBoxes(root);
    for (const f of root.querySelectorAll('[data-market-control]')) {
      f.disabled = !(f.dataset.marketControl === 'offers' && hasDiscounts) && !market[f.dataset.marketControl].some(f.dataset.marketControl === 'offers' ? validOffer : validRating);
      f.closest('label').hidden = f.disabled;
    }
    // Umbral sin libros: desactivado.
    const best = Math.max(0, ...cards.map(card => Math.max(0, ...matchingOffers(card, {}).map(o => o.pct))));
    for (const o of root.querySelectorAll('[data-filter="descuento"] option')) if (o.value) o.disabled = !readingOffers.pending && Number(o.value) > best;
    const valid = {offers: validOffer, ratings: validRating, sales_ranks: validRank};
    for (const o of root.querySelectorAll('[data-sort-market]')) { const k = o.dataset.sortMarket; o.disabled = !market[k]?.some(valid[k]); o.hidden = o.disabled && k === 'sales_ranks'; }
    for (const f of fields) if ((f.disabled || (f.tagName === 'SELECT' && f.selectedOptions[0]?.disabled)) && f.value) f.value = f.dataset.filter === 'orden' ? 'editorial' : '';

  }
  let lastQuery = null, lastNormalized = [''];
  const queryOf = v => { const q = v.q || ''; if (q !== lastQuery) { lastQuery = q; lastNormalized = searchQuery(q).split(' '); } return lastNormalized; };
  const boundsOf = card => { const m = memoFor(card); if (m.lower == null) { const published = card.dataset.published, month = card.dataset.publishedMonth, year = card.dataset.year; m.lower = published || (month ? month + '-01' : year ? year + '-01-01' : ''); m.upper = published || (month ? new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5)), 0)).toISOString().slice(0, 10) : year ? year + '-12-31' : ''); } return m; };
  const lowerOf = card => boundsOf(card).lower;
  const rangeOf = card => { const pages = Number(card.dataset.pages); return !pages ? '' : pages < 200 ? 'breve' : pages < 400 ? 'media' : pages < 600 ? 'larga' : 'muy-larga'; };
  // Condiciones que no son casillas: búsqueda, estado, extensión, fechas, nota, precio y descuento.
  const baseMatch = (card, v) => queryOf(v).every(term => searchIndex.get(card).includes(term)) && estadoOk(card, v) && (!v.paginas || v.paginas === rangeOf(card)) && (!v.desde || (boundsOf(card).upper && boundsOf(card).upper >= v.desde)) && (!v.hasta || (lowerOf(card) && lowerOf(card) <= v.hasta)) && ratingOk(card, v) && priceOk(card, v) && (!v.descuento || matchingOffers(card, v).length > 0);
  const facetMatch = (card, v, k) => {
    const chosen = pick(v[k]);
    if (!chosen.length) return true;
    if (k === 'grupo') return chosen.some(x => cardGroups(card).includes(x));
    if (k === 'formato') { const formats = cardFormats(card); return chosen.some(x => formats.has(x)); }
    const cats = cardCategories(card); return chosen.some(x => cats.includes(x));
  };
  function matches(card, v) {
    return baseMatch(card, v) && FACETS.every(k => facetMatch(card, v, k));
  }
  // Cada filtro cuenta con los demás aplicados: una opción sin libros se atenúa (si está marcada, no se oculta).
  function facetValues(card, k) {
    if (k === 'formato') return cardFormats(card);
    const m = memoFor(card), key = k === 'grupo' ? 'groupSet' : 'catSet';
    return m[key] || (m[key] = new Set(k === 'grupo' ? cardGroups(card) : cardCategories(card)));
  }
  function renderFacets(v) {
    if (!form) return;
    const typed = pick(v.grupo).length > 0;
    // Una ficha cuenta para la faceta k si cumple todo salvo, como mucho, la propia k.
    const totalsBy = new Map(FACETS.map(k => [k, new Set()])), countsBy = new Map(FACETS.map(k => [k, new Map()]));
    // Descuento y precio se cumplen con una edición concreta: con «Ofertas 5 %» el Kindle solo cuenta los libros cuyo
    // Kindle tiene esa oferta, no los que la tienen en papel. Se evalúa cada formato como si fuera el único elegido.
    const perFormat = !v.precio_formato && Boolean(v.descuento || v.precio_min || v.precio_max), others = FACETS.filter(k => k !== 'formato');
    const bump = (k, x) => { const counts = countsBy.get(k); counts.set(x, (counts.get(x) || 0) + 1); };
    for (const card of cards) {
      for (const k of FACETS) for (const x of facetValues(card, k)) totalsBy.get(k).add(x);
      const failing = others.filter(k => !facetMatch(card, v, k));
      if (!failing.length && FACETS.includes('formato')) for (const x of facetValues(card, 'formato')) if (baseMatch(card, perFormat ? {...v, formato: [x]} : v)) bump('formato', x);
      if (failing.length > 1 || !facetMatch(card, v, 'formato') || !baseMatch(card, v)) continue;
      for (const k of failing.length ? failing : others) for (const x of facetValues(card, k)) bump(k, x);
    }
    for (const k of FACETS) {
      // El generador omite los grupos sin ninguna categoría con libros.
      const group = form.querySelector('[data-facet-group="' + k + '"]');
      if (!group) continue;
      const own = boxes.filter(b => b.dataset.facet === k);
      // Buscador en filtros largos: acota la lista, no la selección.
      let finder = group.querySelector('[data-facet-search]');
      if (!finder && own.length > FACET_SEARCH_FROM) {
        finder = document.createElement('input'); finder.type = 'search'; finder.className = 'catalogue-facet__search'; finder.dataset.facetSearch = '';
        const name = group.querySelector('summary').firstChild.textContent.trim();
        finder.placeholder = 'Buscar en ' + name.toLocaleLowerCase('es') + '…'; finder.setAttribute('aria-label', 'Buscar opciones de ' + name.toLocaleLowerCase('es'));
        finder.addEventListener('input', () => renderFacets(values()));
        finder.addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); });
        group.querySelector('.catalogue-facet__options').before(finder);
      }
      const query = finder ? normalize(finder.value) : '';
      const totals = totalsBy.get(k), counts = countsBy.get(k);
      for (const box of own) {
        const total = totals.has(box.value);
        const count = counts.get(box.value) || 0, label = box.closest('label');
        // Con un tipo de libro elegido solo quedan las opciones de ese tipo (Novela → sus géneros).
        const hide = (!total || (typed && k !== 'grupo' && !count) || (query && !normalize(label.textContent).includes(query))) && !box.checked;
        if (label.hidden !== hide) label.hidden = hide;
        const badge = label.querySelector('[data-facet-count]'), text = '(' + count + ')';
        if (badge.textContent !== text) badge.textContent = text;
        const off = !count && !box.checked;
        if (box.disabled !== off) box.disabled = off;
        label.classList.toggle('is-empty', off);
        if (label.dataset.count !== String(count)) label.dataset.count = count;
      }
      const chosen = own.filter(b => b.checked).length;
      // Marcadas, luego con libros, vacías al final.
      const list = group.querySelector('.catalogue-facet__options'), labels = own.map(b => b.closest('label'));
      labels.forEach((label, i) => { if (label.dataset.order == null) label.dataset.order = i; });
      const rank = label => label.querySelector('input').checked ? 0 : label.classList.contains('is-empty') ? 2 : 1;
      const ordered = [...labels].sort((a, b) => rank(a) - rank(b) || (FIXED_ORDER.includes(k) ? 0 : b.dataset.count - a.dataset.count) || a.dataset.order - b.dataset.order);
      if (ordered.some((label, i) => list.children[i] !== label)) list.prepend(...ordered);
      // Seis opciones a la vista, las de más libros (Casa del Libro, ronda GPT 10/12); el resto tras «Ver todas».
      const shown = ordered.filter(label => !label.hidden), limit = FACET_LIMIT, expanded = group.dataset.expanded === 'true' || Boolean(query);
      let more = group.querySelector('[data-facet-more]');
      if (shown.length > limit + 1 && !more) {
        // El clic lo atiende el delegado de [data-facet-more] (sirve también para el botón del HTML inicial).
        more = document.createElement('button'); more.type = 'button'; more.className = 'catalogue-facet__more'; more.dataset.facetMore = '';
        list.after(more);
      }
      if (more) {
        // Las marcadas nunca se pliegan; con una sola opción de más no compensa el botón.
        const keep = limit;
        const collapsible = shown.length > keep + 1;
        more.hidden = !collapsible;
        shown.forEach((label, i) => label.classList.toggle('is-collapsed', collapsible && !expanded && i >= keep && !label.querySelector('input').checked));
        more.textContent = expanded ? 'Ver menos' : 'Ver todas (' + shown.length + ')';
        more.setAttribute('aria-expanded', String(expanded));
      }
      group.hidden = !query && own.every(b => b.closest('label').hidden);
      group.querySelector('[data-facet-selected]').textContent = chosen ? '(' + chosen + ' elegidas)' : '';
      if (chosen) group.open = true;
    }
  }
  let facetJob = 0, restoredHash = null;
  function apply(save = true) {
    const v = values();
    const nullable = (x, y, desc = false) => x == null ? (y == null ? 0 : 1) : y == null ? -1 : desc ? y - x : x - y;
    const authorDate = card => { const d = cardDates(card), now = today(); const pick = v.estado === 'proximos' ? d.find(x => x > now) : d.filter(x => x <= now).pop(); return pick ? Date.parse(pick) : null; };
    const dateOf = card => { if (card.dataset.dates !== undefined) return authorDate(card); const m = memoFor(card); if (m.date === undefined) m.date = card.dataset.published || card.dataset.publishedMonth || card.dataset.year ? Date.parse(card.dataset.published || (card.dataset.publishedMonth ? card.dataset.publishedMonth + '-01' : card.dataset.year + '-01-01')) : null; return m.date; };
    const rating = card => ratingFor(card.dataset.bookId)?.puntuacion ?? null;
    const compare = (a, b) => {
      // Orden por defecto adaptado: con un filtro de valoración, de menos a más estrellas (3, 3,5, 4…);
      // en próximos lanzamientos, el más cercano primero.
      // Novedades es una vista cronológica: la fecha manda también con un filtro de valoración.
      if (v.orden === 'editorial' && v.estado === 'novedades') return freshDate(b).localeCompare(freshDate(a)) || nullable(dateOf(a), dateOf(b), true);
      if (v.orden === 'editorial' && v.valoracion) return nullable(rating(a), rating(b)) || nullable(dateOf(a), dateOf(b), true);
      if (v.orden === 'editorial' && v.estado === 'proximos') return nullable(dateOf(a), dateOf(b));
      switch (v.orden) {
        case 'editorial': case 'fecha_desc': case 'fecha_asc': return nullable(dateOf(a), dateOf(b), v.orden !== 'fecha_asc');
        case 'paginas_asc': case 'paginas_desc': return nullable(Number(a.dataset.pages) || null, Number(b.dataset.pages) || null, v.orden === 'paginas_desc');
        case 'precio_tapa-dura': case 'precio_tapa-blanda': case 'precio_ebook': case 'precio_audiolibro': { const format = [v.orden.slice(7)]; return nullable(priceOf(a, format), priceOf(b, format)); }
        // Con puesto primero; el resto, por fecha.
        case 'ventas': return nullable(rankFor(a.dataset.bookId), rankFor(b.dataset.bookId)) || nullable(dateOf(a), dateOf(b), true);
        case 'nombre': return (a.dataset.sortName || a.dataset.title || '').localeCompare(b.dataset.sortName || b.dataset.title || '', 'es', {sensitivity: 'base'});
        case 'libros_desc': return nullable(Number(a.dataset.books) || null, Number(b.dataset.books) || null, true) || nullable(dateOf(a), dateOf(b), true);
        case 'destacados': return (Number(b.dataset.score) || 0) - (Number(a.dataset.score) || 0) || nullable(dateOf(a), dateOf(b), true);
        case 'nacimiento_asc': case 'nacimiento_desc': return nullable(Number(a.dataset.born) || null, Number(b.dataset.born) || null, v.orden === 'nacimiento_desc');
        case 'valoracion_desc': return nullable(ratingFor(a.dataset.bookId)?.puntuacion ?? null, ratingFor(b.dataset.bookId)?.puntuacion ?? null, true);
        default: return 0;
      }
    };
    // Filtrar antes de ordenar: solo se ordenan los resultados.
    const liked = card => v.preferir ? cardCategories(card).includes(v.preferir) : false;
    const grid = root.querySelector('[data-catalogue-grid]'), found = cards.filter(card => matches(card, v)).sort((a, b) => liked(b) - liked(a) || compare(a, b) || originalOrder.get(a) - originalOrder.get(b)), visible = found.length;
    for (const card of found) card.toggleAttribute('data-mood-match', liked(card));
    // Recuentos de facetas tras el pintado (INP).
    const job = ++facetJob;
    root.dataset.facetsPending = 'true';
    requestAnimationFrame(() => setTimeout(() => { if (job === facetJob) { renderFacets(values()); delete root.dataset.facetsPending; } }, 0));
    const pages = Math.max(1, Math.ceil(visible / pageSize));
    // Con las ofertas sin confirmar los resultados son provisionales: se pinta la última página posible sin olvidar la pedida.
    const held = !save && readingOffers.pending;
    if (!held) currentPage = Math.min(currentPage, pages);
    const shownPage = Math.min(currentPage, pages);
    const page = found.slice((shownPage - 1) * pageSize, shownPage * pageSize), shown = new Set(page);
    // Mover todas las fichas en cada clic hacía que Clarity reserializara ~90.000 nodos: solo se mueven las de la página.
    page.forEach(materialize);
    if (grid && page.some((card, i) => grid.children[i] !== card)) grid.prepend(...page);
    for (const card of cards) { const hide = !shown.has(card); if (card.hidden !== hide) card.hidden = hide; }
    renderPagination(pages, visible);
    if (form) {
      const refineCount = root.querySelector('[data-catalogue-refine-count]');
      const upcomingLink = root.querySelector('[data-catalogue-upcoming]'); if (upcomingLink) upcomingLink.hidden = v.estado === 'proximos' || v.estado === 'todos' || !!root.querySelector('[data-catalogue-views]');
      // Vistas (pestañas-enlace): la actual lleva aria-current y cada enlace conserva los demás filtros.
      // data-vista en el catálogo: en «Novedades» la etiqueta «Novedad» de cada tarjeta sobra (revisión GPT 11/12).
      if (root.dataset.vista !== effectiveView(v)) root.dataset.vista = effectiveView(v);
      for (const a of root.querySelectorAll('[data-catalogue-view]')) {
        const view = a.dataset.catalogueView, current = view === effectiveView(v);
        if (current) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
        const hash = stateHash({...v, estado: view === 'publicados' && !v.q ? '' : view, orden: view === 'novedades' && !current ? 'editorial' : v.orden}), href = hash.size ? '#' + hash : '#';
        if (a.getAttribute('href') !== href) a.setAttribute('href', href);
      }
      if (refineCount) { const active = fields.filter(f => !['q', 'orden', 'estado'].includes(f.dataset.filter) && f.value && !f.disabled).length + boxes.filter(b => b.checked).length; refineCount.textContent = active ? '· ' + active + (active === 1 ? ' activo' : ' activos') : ''; }
      root.querySelector('[data-catalogue-count]').textContent = noun(visible) + (pages > 1 ? ' · página ' + shownPage + ' de ' + pages : ''); root.querySelector('[data-catalogue-empty]').hidden = visible !== 0;
      renderActive(v); renderRelax(v, visible);
      const seeButton = root.querySelector('[data-catalogue-refine-apply]'); if (seeButton) { seeButton.textContent = 'Ver ' + noun(visible); seeButton.disabled = visible === 0; }
      const refineNone = root.querySelector('[data-catalogue-refine-none]'); if (refineNone) refineNone.hidden = visible !== 0;
      // Lector de pantalla: el recuento del cajón se anuncia una vez parado (300 ms), no en cada casilla.
      const refineStatus = root.querySelector('[data-catalogue-refine-status]');
      if (refineStatus) { clearTimeout(refineStatusTimer); refineStatusTimer = setTimeout(() => { const text = refineFrozen ? (visible ? noun(visible) + '.' : refineNone?.textContent || '') : ''; if (refineStatus.textContent !== text) refineStatus.textContent = text; }, 300); }
      markPrices();
      if (save && !refineFrozen) { const hash = stateHash(v); if (currentPage > 1) hash.set('pagina', String(currentPage)); const next = location.pathname + location.search + (hash.size ? '#' + hash : ''); if (pushNext && next !== location.pathname + location.search + location.hash) history.pushState(null, '', next); else history.replaceState(null, '', next); restoredHash = location.hash; }
      else if (!held && location.hash === restoredHash) {
        // #pagina fuera de rango: se corrige sin historial ni hashchange. Solo si el hash es el que se restauró: un
        // refresh (pageshow, intervalo de 60 s) entre `location.hash = X` y su hashchange reescribía la página del
        // hash nuevo con la vieja (paridad de filtros intermitente, 07/12).
        const hash = new URLSearchParams(location.hash.slice(1)), page = currentPage > 1 ? String(currentPage) : null;
        if (hash.get('pagina') !== page && (hash.has('pagina') || page)) { if (page) hash.set('pagina', page); else hash.delete('pagina'); history.replaceState(history.state, '', location.pathname + location.search + (hash.size ? '#' + hash : '')); restoredHash = location.hash; }
      }
    }
  }
  // Resumen de lo aplicado (David, 09/11): una etiqueta por filtro con su ×, «Eliminar filtros» junto al recuento y
  // «Eliminar todos» al final. Ordenar no es filtrar; «Mostrar» solo cuenta si no es el de siempre (ya publicados).
  const textOf = el => el.textContent.replace(/\s+/g, ' ').trim();
  const dateText = iso => { const [y, m, d] = iso.split('-'); return d + '/' + m + '/' + y; };
  function activeFilters(v) {
    const out = [];
    for (const f of fields) {
      const k = f.dataset.filter, value = f.value.trim();
      if (!value || f.disabled || k === 'orden' || k === 'preferir') continue;
      // El formato del precio solo acota junto a un mínimo o un máximo: solo, no filtra nada.
      if (k === 'precio_formato' && !v.precio_min && !v.precio_max) continue;
      const name = textOf(f.closest('label')?.firstChild || f);
      let text;
      if (k === 'q') text = '«' + value + '»';
      else if (k === 'precio_min') text = 'Desde ' + value.replace('.', ',') + ' €';
      else if (k === 'precio_max') text = 'Hasta ' + value.replace('.', ',') + ' €';
      else if (k === 'precio_formato') { const t = textOf(f.selectedOptions[0]); text = 'Precio en ' + (t === 'Kindle' ? t : t.toLocaleLowerCase('es')); }
      else if (k === 'estado') text = value === 'todos' ? 'Publicados y próximos' : textOf(f.selectedOptions[0]);
      else if (f.type === 'date') text = name + ' ' + dateText(value);
      else if (f.tagName === 'SELECT') text = textOf(f.selectedOptions[0]);
      else text = name + ': ' + value;
      // without: el mismo estado sin este filtro, sin tocar el formulario (las sugerencias de cero resultados recuentan así).
      out.push({text, clear: () => { f.value = ''; }, without: s => ({...s, [k]: ''})});
    }
    // Mismo criterio que values(): una casilla marcada cuenta en su faceta.
    for (const box of boxes) if (box.checked) { const k = box.dataset.facet; out.push({text: textOf(box.nextElementSibling), clear: () => { box.checked = false; }, without: s => ({...s, [k]: (s[k] || []).filter(x => x !== box.value)})}); }
    return out;
  }
  // Cero resultados (GPT 09/12, patrón Baymard): cuántos saldrían quitando cada filtro, los tres que más abren primero.
  // Solo se proponen salidas con resultados; si ninguna basta, queda «Eliminar todos». Nunca se quita nada solo.
  // Recontar cuesta un filtrado por filtro activo (≈150 ms con 20 000 libros y CPU 4x): se calcula sobre copias del
  // estado (el formulario no se toca), en bloques de ~10 ms que ceden el hilo, y lo anula el apply siguiente: cada
  // tecla, casilla, fecha o hashchange llama a apply en el acto (no hay debounce), así que nada más hace falta.
  // Un escuchador de change aparte llegaba después del apply y mataba el cálculo recién lanzado (medido 09/12).
  let relaxToken = 0;
  function renderRelax(v, visible) {
    const empty = root.querySelector('[data-catalogue-empty]');
    if (!empty) return;
    let holder = empty.querySelector('.catalogue-relax');
    if (!holder) { holder = document.createElement('div'); holder.className = 'catalogue-relax'; const title = empty.querySelector('h2'); if (title) title.after(holder); else empty.prepend(holder); }
    // Si el foco estaba en una sugerencia que se va a borrar (otro apply con el botón enfocado), pasa al encabezado.
    if (holder.contains(document.activeElement)) { const heading = root.querySelector('.catalogue-results-head h2'); if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); } }
    holder.replaceChildren();
    const token = ++relaxToken;
    holder.hidden = true;
    const active = visible ? [] : activeFilters(v);
    if (!active.length) return;
    const counts = active.map(() => 0), states = active.map(item => item.without(v));
    // Bloque de ~200 evaluaciones sea cual sea el número de filtros: el reloj solo se mira entre bloques.
    let at = 0; const batch = Math.max(1, Math.floor(200 / states.length));
    const step = () => {
      if (token !== relaxToken) return;
      const until = performance.now() + 10;
      while (at < cards.length && performance.now() < until) {
        const end = Math.min(cards.length, at + batch);
        for (; at < end; at++) for (let i = 0; i < states.length; i++) if (matches(cards[at], states[i])) counts[i]++;
      }
      if (at < cards.length) setTimeout(step, 0);
      else fillRelax(holder, active.map((item, i) => ({item, n: counts[i]})));
    };
    setTimeout(step, 0);
  }
  function fillRelax(holder, all) {
    const options = all.filter(o => o.n > 0).sort((a, b) => b.n - a.n).slice(0, 3);
    holder.hidden = false;
    const lead = document.createElement('p');
    lead.textContent = options.length ? 'Amplía tu búsqueda quitando un filtro:' : 'Quitar un solo filtro no es suficiente. Prueba a combinar menos filtros.';
    holder.append(lead);
    // Se anuncia por el recuento (ya es role=status): apply lo reescribe y borra el añadido.
    const count = root.querySelector('[data-catalogue-count]');
    if (count) { const said = document.createElement('span'); said.className = 'sr-only'; said.textContent = options.length ? '. ' + (options.length === 1 ? 'Hay una opción' : 'Hay ' + options.length + ' opciones') + ' para ampliar la búsqueda' : '. Quitar un solo filtro no es suficiente'; count.append(said); }
    if (!options.length) return;
    const list = document.createElement('ul'); list.className = 'catalogue-relax__list';
    for (const {item, n} of options) {
      const li = document.createElement('li'), button = document.createElement('button');
      button.type = 'button'; button.className = 'catalogue-chip';
      button.textContent = 'Quitar ' + (item.text.startsWith('«') ? item.text : '«' + item.text + '»') + ' · ' + noun(n);
      button.addEventListener('click', () => {
        item.clear(); currentPage = 1; apply();
        const heading = root.querySelector('.catalogue-results-head h2');
        if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'nearest'}); }
      });
      li.append(button); list.append(li);
    }
    holder.append(list);
  }
  function renderActive(v) {
    const holder = root.querySelector('[data-catalogue-active]'), link = root.querySelector('[data-catalogue-clear]');
    if (!holder) return;
    const active = activeFilters(v);
    holder.replaceChildren(); holder.hidden = !active.length; if (link) link.hidden = !active.length;
    if (!active.length) return;
    const list = document.createElement('ul'); list.className = 'catalogue-active__list'; list.setAttribute('aria-label', 'Filtros aplicados');
    for (const item of active) {
      const li = document.createElement('li'), chip = document.createElement('button');
      chip.type = 'button'; chip.className = 'catalogue-chip'; chip.setAttribute('aria-label', 'Quitar el filtro ' + item.text);
      const label = document.createElement('span'); label.textContent = item.text;
      const x = document.createElement('span'); x.setAttribute('aria-hidden', 'true'); x.className = 'catalogue-chip__x'; x.textContent = '×';
      chip.append(label, x);
      chip.addEventListener('click', () => { item.clear(); currentPage = 1; apply(); (root.querySelector('.catalogue-chip') || root.querySelector('.catalogue-results-head h2')).focus({preventScroll: true}); });
      li.append(chip); list.append(li);
    }
    const all = document.createElement('button'); all.type = 'button'; all.className = 'catalogue-clear-link'; all.textContent = 'Eliminar todos';
    all.addEventListener('click', clearAll);
    holder.append(list, all);
  }
  function clearAll() {
    for (const f of fields) f.value = f.dataset.filter === 'orden' ? f.value : '';
    for (const box of boxes) box.checked = false;
    currentPage = 1; apply();
    const heading = root.querySelector('.catalogue-results-head h2'); heading.tabIndex = -1; heading.focus({preventScroll: true});
  }
  const pageFromHash = raw => /^\d+$/.test(raw || '') ? Math.max(1, Math.min(100000, Number(raw))) : 1;
  function restore() {
    restoredHash = location.hash;
    const params = new URLSearchParams(location.hash.slice(1));
    currentPage = pageFromHash(params.get('pagina'));
    for (const f of fields) { if (f.type === 'date' && f === document.activeElement) continue; const v = params.get(f.dataset.filter) || (f.dataset.filter === 'orden' ? 'editorial' : ''); f.value = f.tagName === 'SELECT' && ![...f.options].some(o => o.value === v) ? (f.dataset.filter === 'orden' ? 'editorial' : '') : v; }
    for (const box of boxes) box.checked = params.getAll(box.dataset.facet).includes(box.value);
    // Enlaces antiguos con #novedad=N: el filtro se quitó (09/11) y equivale a «Publicado desde» hace N días.
    const rawLegacy = params.get('novedad') || '', legacy = /^[0-9]+$/.test(rawLegacy) ? Math.min(Number(rawLegacy), 36500) : 0, since = form?.querySelector('[data-filter="desde"]');
    // Solo enteros (7basura o 1e3 no cuentan) y acotado: un N enorme daba una fecha inválida y el RangeError dejaba
    // el catálogo sin arrancar. Se restan días del calendario de Madrid, no tandas de 24 h (fallaba en el cambio de hora).
    if (legacy > 0 && since && !since.value) { const [y, m, d] = madridDate.format(new Date()).split('-').map(Number); since.value = new Date(Date.UTC(y, m - 1, d - legacy)).toISOString().slice(0, 10); }
    apply(false);
  }
  function renderPagination(pages) {
    if (!form) return;
    // Página pintada (la pedida puede quedar fuera mientras las ofertas siguen sin confirmar).
    const at = Math.min(currentPage, pages);
    let nav = root.querySelector('[data-catalogue-pagination]');
    if (!nav) {
      nav = document.createElement('nav'); nav.className = 'catalogue-pagination';
      nav.dataset.cataloguePagination = ''; nav.setAttribute('aria-label', 'Páginas del catálogo');
      root.querySelector('[data-catalogue-grid]').after(nav);
    }
    nav.replaceChildren(); nav.hidden = pages <= 1;
    const move = (label, page, disabled) => {
      const button = document.createElement('button'); button.type = 'button';
      button.textContent = label; button.disabled = disabled;
      button.addEventListener('click', () => {
        currentPage = page; pushNext = true; apply(); pushNext = false;
        const heading = root.querySelector('.catalogue-results-head h2');
        heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'start'});
      });
      return button;
    };
    // Números pulsables: primera, última y las vecinas de la actual; el resto se resume con «…».
    const numbers = document.createElement('span'); numbers.className = 'catalogue-pagination__pages';
    let last = 0;
    for (let page = 1; page <= pages; page++) {
      if (page !== 1 && page !== pages && Math.abs(page - at) > 1) continue;
      if (page - last > 1) { const gap = document.createElement('span'); gap.className = 'catalogue-pagination__gap'; gap.setAttribute('aria-hidden', 'true'); gap.textContent = '…'; numbers.append(gap); }
      const number = move(String(page), page, false); number.setAttribute('aria-label', 'Página ' + page);
      if (page === at) number.setAttribute('aria-current', 'page');
      numbers.append(number); last = page;
    }
    const position = document.createElement('span'); position.className = 'catalogue-pagination__position'; position.textContent = 'Página ' + at + ' de ' + pages;
    // Caja «Ir a la página»: con cientos de páginas no se imprimen todos los números.
    const jump = document.createElement('form'); jump.className = 'catalogue-pagination__jump';
    const label = document.createElement('label'); label.textContent = 'Ir a la página ';
    const input = document.createElement('input'); Object.assign(input, {type: 'number', min: 1, max: pages, value: at, required: true});
    input.inputMode = 'numeric'; label.append(input);
    const go = document.createElement('button'); go.type = 'submit'; go.textContent = 'Ir';
    jump.append(label, ' ', go);
    jump.addEventListener('submit', event => {
      event.preventDefault();
      const raw = input.value.trim();
      currentPage = /^\d+$/.test(raw) ? Math.max(1, Math.min(pages, Number(raw))) : currentPage; pushNext = true; apply(); pushNext = false;
      const heading = root.querySelector('.catalogue-results-head h2');
      heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'start'});
    });
    nav.append(move('← Anterior', at - 1, at === 1), numbers, move('Siguiente →', at + 1, at === pages), position, jump);
  }
  function setupQuiz() {
    if (!form || !cards.length) return;
    const quiz = root.querySelector('.catalogue-quiz');
    if (!quiz) return;
    const panel = quiz.querySelector('.catalogue-quiz__panel');
    panel.replaceChildren();
    let criteria = {}, index = 0, history = [], started = false, done = false, quiet = quizPage;
    const section = quizPage ? root.querySelector('#catalogo') : null;
    const optionsFrom = name => FACETS.includes(name) ? boxes.filter(b => b.dataset.facet === name && !b.value.startsWith('sin-')).map(b => ({label: b.nextElementSibling.textContent, values: {[name]: b.value}})) : [...(fields.find(f => f.dataset.filter === name)?.options || [])].filter(o => o.value && !o.disabled).map(o => ({label: o.textContent, values: {[name]: o.value}}));
    const steps = [
      {key: 'grupo', question: '¿Qué tipo de libro buscas?', options: () => optionsFrom('grupo')},
      {key: 'novedad', question: '¿Buscas algo recién publicado?', single: true, options: () => [
        {label: 'Sí, de los últimos 30 días', values: {desde: new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10)}},
        {label: 'Un próximo lanzamiento', values: {estado: 'proximos'}}]},
      {key: 'genero', question: '¿Qué género te apetece?', options: () => optionsFrom('genero')},
      // Emoción (D5): no filtra; las fichas que coinciden salen primero y el resto sigue en los resultados. Se pregunta si
      // hay al menos dos emociones con 5 libros o más entre lo que queda; cada opción dice cuántos coinciden.
      {key: 'emocion', question: '¿Qué te apetece sentir al leer?', note: 'Las lecturas con esa emoción saldrán primero, sin descartar las demás.', prefer: true, min: 5, counts: true, options: () => optionsFrom('emocion').map(o => ({label: o.label, values: {preferir: o.values.emocion}}))},
      {key: 'edad', question: '¿Para quién buscas el libro?', options: () => optionsFrom('edad')},
      {key: 'epoca', question: '¿De qué época?', options: () => optionsFrom('epoca')},
      {key: 'paginas', question: '¿Cuánto te apetece leer?', options: () => optionsFrom('paginas')},
      {key: 'formato', question: '¿Tienes un formato en mente?', options: () => optionsFrom('formato')},
      // El presupuesto se aplica al formato elegido antes (si lo hay), nunca mezclando Kindle y papel en silencio.
      {key: 'precio_max', single: true, question: () => criteria.formato ? '¿Qué presupuesto prefieres en ' + optionsFrom('formato').find(o => o.values.formato === criteria.formato).label.toLocaleLowerCase('es') + '?' : '¿Qué presupuesto prefieres (en cualquier formato)?', options: () => [10, 20, 30].map(price => ({label: 'Hasta ' + price + ' €', values: {precio_max: String(price)}}))}
    ];
    // Adaptativo: solo opciones que acotan lo que queda. Una faceta con menos de dos opciones reales se salta sin elegir
    // por el lector (GPT 09/12: «Adultos» + «Me da igual» solo quitaría los libros sin edad, que siguen dentro). Las
    // preguntas de sí o no (novedad, presupuesto: «single») sí valen con una opción: acotar ya es la decisión.
    const usable = step => {
      const rest = cards.filter(card => matches(card, criteria)), left = rest.length;
      const found = step.prefer
        ? step.options().map(o => ({...o, n: rest.filter(card => cardCategories(card).includes(o.values.preferir)).length})).filter(o => o.n >= step.min)
        : step.options().map(o => ({...o, n: cards.filter(card => matches(card, {...criteria, ...o.values})).length})).filter(o => o.n >= (step.min || 1) && o.n < left);
      return found.length < (step.single ? 1 : 2) ? [] : found;
    };
    const button = (label, action) => {
      const element = document.createElement('button'); element.type = 'button'; element.textContent = label;
      element.addEventListener('click', action); return element;
    };
    const reset = () => { criteria = {}; index = 0; history = []; done = false; render(); };
    const showResults = () => {
      for (const field of fields) field.value = criteria[field.dataset.filter] || (field.dataset.filter === 'orden' ? 'editorial' : '');
      for (const box of boxes) box.checked = pick(criteria[box.dataset.facet]).includes(box.value);
      if (section) section.hidden = false;
      currentPage = 1; apply(); done = true; render();
      const result = root.querySelector('.catalogue-results-head h2'); result.tabIndex = -1; result.focus({preventScroll: true}); result.scrollIntoView({block: 'start'});
    };
    function render() {
      panel.replaceChildren();
      const count = cards.filter(card => matches(card, criteria)).length;
      // Con tres libros o menos no tiene sentido seguir preguntando.
      if (count <= 3) index = steps.length;
      while (index < steps.length && !usable(steps[index]).length) index++;
      const status = document.createElement('p'); status.className = 'catalogue-quiz__progress'; status.setAttribute('role', 'status');
      const heading = document.createElement('h2'); heading.tabIndex = -1;
      const note = document.createElement('p'); note.className = 'catalogue-quiz__note'; note.hidden = true;
      const choices = document.createElement('div'); choices.className = 'catalogue-quiz__choices';
      if (done) {
        // El test sigue abierto con los resultados aplicados.
        const v = values(), shown = cards.filter(card => matches(card, v));
        status.textContent = 'Resultados del test aplicados · ' + noun(shown.length);
        heading.textContent = shown.length ? 'Estos son tus ' + NOUN[1] : 'No hemos encontrado libros con todas tus preferencias. Prueba a cambiar el género, el formato o el presupuesto.';
        if (shown.length && v.preferir && !shown.some(card => cardCategories(card).includes(v.preferir))) { note.textContent = 'No hay coincidencias registradas con esa emoción, pero estos libros encajan con tus demás preferencias.'; note.hidden = false; }
        if (section) choices.append(button('Cambiar mis preferencias', () => { form.reset(); section.hidden = true; reset(); if (location.hash) window.history.replaceState(window.history.state, '', location.pathname + location.search); }));
        else choices.append(button('Restablecer filtros', () => { form.reset(); reset(); }));
      } else if (index < steps.length) {
        const question = steps[index].question;
        heading.textContent = typeof question === 'function' ? question() : question;
        if (steps[index].note) { note.textContent = steps[index].note; note.hidden = false; }
        for (const option of [...usable(steps[index]), {label: 'Me da igual, continuar', values: {}}]) {
          choices.append(button(steps[index].counts && option.n ? option.label + ' · ' + option.n.toLocaleString('es') : option.label, () => {
            history.push({index, criteria: {...criteria}}); criteria = {...criteria, ...option.values}; index++; render();
          }));
        }
      } else {
        status.textContent = noun(count) + (count === 1 ? ' encaja con tus respuestas' : ' encajan con tus respuestas');
        heading.textContent = count ? 'Tu próxima lectura te espera' : 'Los datos han cambiado. Prueba otra selección';
        if (count) choices.append(button('Ver mis resultados', showResults));
      }
      const actions = document.createElement('div'); actions.className = 'catalogue-filter-actions';
      // Desde la primera pregunta se puede saltar al catálogo con lo respondido hasta ahora.
      if (!done && index < steps.length) { const now = button('Mostrar ya los resultados (' + noun(count) + ')', showResults); now.className = 'catalogue-quiz__now'; actions.append(now); }
      if (history.length) actions.append(button('← Volver', () => { const previous = history.pop(); done = false; index = previous.index; criteria = previous.criteria; render(); }));
      actions.append(button('Empezar de nuevo', reset));
      status.hidden = !status.textContent;
      panel.append(status, heading, note, choices, actions);
      // En su página, la primera pregunta se pinta al cargar: sin robar el foco ni saltar.
      if (quiet) quiet = false; else heading.focus({preventScroll: true});
    }
    if (quizPage) {
      // Un enlace con estado (#genero=…) abre directamente los resultados.
      if (location.hash.slice(1)) {
        const v = values();
        criteria = Object.fromEntries(Object.entries(v).filter(([k, x]) => k !== 'orden' && (Array.isArray(x) ? x.length : x)));
        done = true; if (section) section.hidden = false;
      }
      started = true; render(); return;
    }
    quiz.addEventListener('toggle', () => { if (quiz.open && !started) { started = true; render(); } });
  }
  const enableControls = on => {
    if (!form) return;
    form.querySelector('fieldset').disabled = !on; form.querySelector('[type="reset"]').disabled = !on;
    for (const select of root.querySelectorAll('[data-filter="orden"], [data-filter="estado"], [data-filter="q"], [data-catalogue-refine-toggle]')) select.disabled = !on;
    const viewsNav = root.querySelector('[data-catalogue-views]'); if (viewsNav) viewsNav.toggleAttribute('data-ready', on);
  };
  let hydrated = !continuation.length, ready = false, payload = null, touched = false;
  // Solo datos de mercado de libros presentes en la página (se recalcula al añadir el resto del catálogo).
  const adoptMarket = () => {
    if (!payload) return;
    const ids = new Set([...root.querySelectorAll('[data-catalogue-book]')].map(el => el.dataset.bookId)), known = x => x && typeof x === 'object' && ids.has(x.libro_id);
    market = { offers: payload.offers.filter(known), ratings: payload.ratings.filter(known), sales_ranks: (Array.isArray(payload.sales_ranks) ? payload.sales_ranks : []).filter(known) };
  };
  // Listo para las pruebas cuando también se sabe si las ofertas siguen vigentes.
  const markReady = () => { if (ready && !readingOffers.pending) root.dataset.catalogueReady = 'true'; };
  const refresh = () => { pruneOffers(); renderNovelty(); renderMarket(); if (ready) apply(false); };
  readingOffers.onChange(() => { renderMarket(); if (ready) { apply(false); markReady(); } });
  window.addEventListener('pageshow', refresh); document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); }); setInterval(() => { if (!document.hidden) refresh(); }, 60000);
  // no-cache y no no-store (09/12): igual de fresco (revalida con ETag), pero en cada ficha siguiente es un 304 vacío
  // en vez de volver a bajar ~150 KB de mercado.
  if (root.dataset.catalogueMarket !== 'off') fetch('/assets/reading-market.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).then(p => { if (p?.schema_version === 1 && Array.isArray(p.offers) && Array.isArray(p.ratings)) { payload = p; adoptMarket(); renderMarket(); if (ready) restore(); } }).catch(() => { /* The static catalogue stays available. */ }); refresh();
  if (document.fonts) document.fonts.load('1em "CatalogueNovelty"').then(faces => { root.classList.add(faces.length ? 'catalogue-fonts-ready' : 'catalogue-fonts-failed'); }).catch(() => root.classList.add('catalogue-fonts-failed'));
  else root.classList.add('catalogue-fonts-failed');
  if (form) {
    // «Ocultar filtros» (escritorio): el botón va fuera del lateral, con los filtros activos a la vista; la preferencia
    // se guarda en localStorage y en móvil (≤900 px) no se aplica: allí manda el botón «Filtros». Se monta antes de
    // hidratar para que la preferencia se vea al cargar; pulsarlo no descarga el catálogo.
    const layout = root.querySelector('.catalogue-layout'), sidebar = layout?.querySelector(':scope>.catalogue-sidebar'), countLine = layout?.querySelector('.catalogue-count-line');
    // En la página del test no hay barra lateral a la vista (CSS): un «Ocultar filtros» no haría nada.
    if (sidebar && countLine && !quizPage) {
      const KEY = 'catalogue-filters-hidden', toggle = document.createElement('button');
      toggle.type = 'button'; toggle.className = 'catalogue-clear-link catalogue-filters-toggle'; sidebar.id ||= 'catalogue-sidebar'; toggle.setAttribute('aria-controls', sidebar.id);
      const show = hidden => { layout.classList.toggle('is-filters-hidden', hidden); toggle.textContent = hidden ? 'Mostrar filtros' : 'Ocultar filtros'; toggle.setAttribute('aria-expanded', String(!hidden)); };
      let stored = false; try { stored = localStorage.getItem(KEY) === '1'; } catch { /* sin almacenamiento */ }
      show(stored); countLine.prepend(toggle);
      toggle.addEventListener('click', () => { const hidden = !layout.classList.contains('is-filters-hidden'); show(hidden); try { if (hidden) localStorage.setItem(KEY, '1'); else localStorage.removeItem(KEY); } catch { /* sin almacenamiento */ } });
    }
    // «Ver todas»/«Ver menos»: delegado, para el botón del HTML inicial y para los que crea renderFacets. Antes de
    // hidratar despliega las casillas estáticas sin descargar el catálogo; después repinta con los recuentos.
    form.addEventListener('click', event => {
      const more = event.target.closest?.('[data-facet-more]'), group = more?.closest('[data-facet-group]');
      if (!group) return;
      const expanded = group.dataset.expanded !== 'true';
      group.dataset.expanded = String(expanded);
      if (ready) { renderFacets(values()); return; }
      more.dataset.total ||= more.textContent;
      [...group.querySelectorAll('.catalogue-facet__options > label')].filter(label => !label.hidden).forEach((label, i) => label.classList.toggle('is-collapsed', !expanded && i >= FACET_LIMIT && !label.querySelector('input').checked));
      more.textContent = expanded ? 'Ver menos' : more.dataset.total;
      more.setAttribute('aria-expanded', String(expanded));
    });
  }
  if (!hydrated) {
    // Controles usables desde el principio: lo que el lector marque mientras carga se aplica al terminar.
    enableControls(true);
    // Enter en el buscador mientras se descarga el catálogo: sin esto el formulario se enviaba y la página recargaba.
    form?.addEventListener('submit', event => { event.preventDefault(); touched = true; });
    root.addEventListener('input', () => { touched = true; }, true);
    root.addEventListener('change', () => { touched = true; }, true);
    let resume = false;
    try { resume = sessionStorage.getItem('catalogue-hydrate') === '1'; sessionStorage.removeItem('catalogue-hydrate'); } catch { /* opcional */ }
    if (!location.hash.slice(1) && !resume && root.dataset.catalogueHydrate !== 'now') await new Promise(resolve => {
      const events = ['pointerdown', 'focusin', 'keydown'], controls = 'input, select, textarea, button, summary, label';
      const go = event => {
        if (event.type !== 'hashchange' && !event.target.closest?.(controls)) return;
        // La caja «Ir a la página» estática navega por sí sola: si hidratara, el paginador nuevo borraría lo tecleado.
        if (event.target.closest?.('[data-catalogue-jump]')) return;
        if (event.target.closest?.('.catalogue-filters-toggle')) return;
        if (event.target.closest?.('[data-facet-more]')) return;  // «Ver todas» se despliega sin descargar el catálogo
        events.forEach(type => root.removeEventListener(type, go, true));
        window.removeEventListener('hashchange', go);
        resolve();
      };
      events.forEach(type => root.addEventListener(type, go, true));
      window.addEventListener('hashchange', go);
    });
    const count = root.querySelector('[data-catalogue-count]');
    if (count) count.textContent = 'Preparando la búsqueda en todo el catálogo…';
    if (!await hydrate()) {
      enableControls(false);
      const progress = quizPage && root.querySelector('.catalogue-quiz__progress');
      if (progress) progress.textContent = 'No se ha podido cargar el test. Recarga la página o busca en el catálogo de libros.';
      return;
    }
    // Una tarea por paso: todo seguido bloqueaba el primer filtro más de un segundo en móviles.
    const pause = () => new Promise(resolve => setTimeout(resolve, 0));
    hydrated = true; await pause(); indexCards(); pruneOffers(); await pause(); adoptMarket(); renderNovelty(); await pause(); renderMarket(); await pause();
  }
  if (form) {
    enableControls(true);
    const refineToggle = root.querySelector('[data-catalogue-refine-toggle]'), refine = form.querySelector('[data-catalogue-refine]');
    const refineDialog = form.querySelector('[data-catalogue-refine-dialog]'), mobile = matchMedia('(max-width: 900px)');
    if (refineToggle && refine && refineDialog?.showModal) {
      // Cajón móvil (GPT r2): el mismo panel pasa al <dialog> (mismo <form>: reset, submit y listeners intactos).
      // Abrir apila una entrada con la misma URL y congela el hash; los filtros se aplican detrás al momento.
      // «Ver N» confirma: vuelve a esa entrada y escribe ahí el hash final. Cerrar, Escape y Atrás cancelan:
      // vuelven y restauran el hash del momento de abrir (que no cambió) con la página que había.
      const home = refine.parentNode, anchor = refine.nextSibling;
      let closing = '';
      const finish = mode => {
        refineFrozen = false;
        if (refineDialog.open) refineDialog.close();
        home.insertBefore(refine, anchor);
        refineToggle.setAttribute('aria-expanded', 'false');
        if (mode === 'confirm') apply(); else restore();
        refineToggle.focus();
      };
      const close = mode => {
        if (!refineFrozen || closing) return;
        closing = mode;
        if (history.state?.catalogueRefine) history.back(); else { closing = ''; finish(mode); }
      };
      const open = () => {
        if (refineFrozen || !mobile.matches) return;
        history.pushState({ ...(history.state || {}), catalogueRefine: true }, '', location.href);
        refineFrozen = true;
        refineDialog.append(refine);
        refineDialog.showModal();
        refineToggle.setAttribute('aria-expanded', 'true');
      };
      window.addEventListener('popstate', event => {
        if (refineFrozen) { const mode = closing || 'cancel'; closing = ''; finish(mode); return; }
        // Adelante hasta la entrada del cajón ya cerrado: se vuelve atrás sin reabrirlo.
        if (event.state?.catalogueRefine) history.back();
      });
      refineToggle.addEventListener('click', open);
      refineDialog.querySelector('[data-catalogue-refine-close]')?.addEventListener('click', () => close('cancel'));
      refine.querySelector('[data-catalogue-refine-apply]')?.addEventListener('click', () => close('confirm'));
      refineDialog.addEventListener('cancel', event => { event.preventDefault(); close('cancel'); });
      // Si el navegador cierra el diálogo por su cuenta (Escape repetido sin activación), cuenta como cancelar.
      refineDialog.addEventListener('close', () => close('cancel'));
      // Pasar a escritorio con el cajón abierto: se queda lo elegido y el panel vuelve a su sitio.
      mobile.addEventListener('change', () => { if (!mobile.matches) close('confirm'); });
    }
    // Fechas al confirmar (change); «hasta» nunca antes de «desde».
    const from = form.querySelector('[data-filter="desde"]'), to = form.querySelector('[data-filter="hasta"]');
    // Mientras se teclea, Chrome da por válida cada cifra del año (11/12/0002…) y lanza «change»: aplicar ahí, o
    // corregir «hasta» con «desde», reescribía el campo a medio escribir y el mes tecleado se perdía (D7, 10/12).
    // Solo cuenta un año de cuatro cifras, y la corrección «hasta ≥ desde» espera a salir del campo.
    const partialDate = f => f.type === 'date' && f.value !== '' && Number(f.value.slice(0, 4)) < 1000;
    const linkDates = (clamp = true) => { if (!from || !to) return; if (clamp && from.value && to.value && to.value < from.value) to.value = from.value; to.min = from.value || '1000-01-01'; from.max = to.value || '2100-12-31'; };
    fields.forEach(f => f.addEventListener(f.type === 'date' ? 'change' : 'input', () => { markPrices(); if (partialDate(f)) return; linkDates(document.activeElement !== f); currentPage = 1; apply(); }));
    [from, to].forEach(f => f?.addEventListener('blur', () => { if (partialDate(f)) return; const before = to?.value; linkDates(); if (to && to.value !== before) { currentPage = 1; apply(); } }));
    boxes.forEach(b => b.addEventListener('change', () => {
      currentPage = 1; apply();
      // Al elegir tipo se abre solo «Género».
      if (b.dataset.facet === 'grupo' && b.checked) for (const group of form.querySelectorAll('[data-facet-group]')) if (group.dataset.facetGroup !== 'grupo') group.open = group.dataset.facetGroup === 'genero' || group.querySelector('input:checked') !== null;
    }));
    root.querySelector('[data-catalogue-clear]')?.addEventListener('click', clearAll);
    form.addEventListener('submit', event => { event.preventDefault(); currentPage = 1; apply(); }); form.addEventListener('reset', () => setTimeout(() => { currentPage = 1; apply(); }, 0)); window.addEventListener('hashchange', restore);
    // Vistas: con el catálogo listo el clic cambia el estado sin saltar arriba (un href «#» vuelve al principio).
    root.addEventListener('click', event => {
      const a = event.target.closest?.('[data-catalogue-view]'), select = root.querySelector('[data-filter="estado"]');
      if (!a || !select || select.disabled || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const view = a.dataset.catalogueView, orden = root.querySelector('[data-filter="orden"]');
      event.preventDefault(); if (a.getAttribute('aria-current') === 'true') return;  // la vista actual no reinicia orden ni página
      select.value = view === 'publicados' && !root.querySelector('[data-filter="q"]')?.value.trim() ? '' : view;
      if (view === 'novedades' && orden) orden.value = 'editorial';
      currentPage = 1; pushNext = true; apply(); pushNext = false;
    });
    // Pestaña abierta a medianoche (Madrid): se recalculan novedades y próximos sin añadir historial.
    let renderedDay = today();
    const refreshDay = () => { const day = today(); if (day === renderedDay) return; renderedDay = day; apply(false); };
    setInterval(refreshDay, 30000); document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshDay(); }); window.addEventListener('focus', refreshDay);
    if (touched && !location.hash.slice(1)) { currentPage = 1; apply(); } else restore();
  }
  setupQuiz();
  // El test pudo abrirse antes de terminar la descarga: se pinta ahora.
  const quizBox = root.querySelector('.catalogue-quiz');
  if (quizBox?.open) quizBox.dispatchEvent(new Event('toggle'));
  ready = true; markReady();
})();
