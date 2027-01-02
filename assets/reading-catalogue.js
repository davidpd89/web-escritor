
'use strict';

// Mejora progresiva solo de los relacionados en fichas; la lista y sus enlaces ya son HTML.
(() => {
  for (const section of document.querySelectorAll('[data-related-carousel]')) {
    const list = section.querySelector('ul'), controls = section.querySelector('[data-related-controls]');
    const previous = section.querySelector('[data-related-prev]'), next = section.querySelector('[data-related-next]');
    if (!list || !controls || !previous || !next) continue;
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => {
      controls.hidden = list.scrollWidth <= list.clientWidth + 2;
      previous.disabled = list.scrollLeft <= 2;
      next.disabled = list.scrollLeft + list.clientWidth >= list.scrollWidth - 2;
    };
    const move = left => list.scrollTo({left, behavior: reduced.matches ? 'instant' : 'smooth'});
    previous.addEventListener('click', () => move(list.scrollLeft - list.clientWidth));
    next.addEventListener('click', () => move(list.scrollLeft + list.clientWidth));
    list.addEventListener('keydown', event => {
      if (event.target !== list || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      if (event.key === 'Home') move(0);
      else if (event.key === 'End') move(list.scrollWidth);
      else {
        const step = (list.firstElementChild?.getBoundingClientRect().width || 160) + parseFloat(getComputedStyle(list).columnGap || '0');
        move(list.scrollLeft + (event.key === 'ArrowRight' ? step : -step));
      }
    });
    list.addEventListener('scroll', update, {passive: true});
    // ResizeObserver ya llama a update() tras el primer layout y antes de pintar; llamarlo aquí además forzaba un
    // layout síncrono de toda la ficha (~360 ms en móvil lento, Lighthouse forced-reflow, 23/12/2026).
    if (typeof ResizeObserver === 'function') new ResizeObserver(update).observe(list);
    else { window.addEventListener('resize', update); update(); }
  }
})();

// Ficha de libro, autor o sello en el móvil: al pasar de largo el botón de compra, una barra abajo lo deja a mano (26/12). La oculta el
// CSS en escritorio, donde la compra está siempre arriba a la derecha.
(() => {
  const compra = document.querySelector('.bk-compra > a.catalogue-buy-link'), titulo = document.querySelector('.bk h1');
  if (!compra || !titulo || typeof IntersectionObserver !== 'function') return;
  const barra = document.createElement('aside'), nombre = document.createElement('span');
  barra.className = 'bk-fija';
  barra.hidden = true;
  // El nombre lo pone la página (data-barra: libro, autor o sello); sin él, el texto del propio botón.
  barra.setAttribute('aria-label', compra.parentElement.dataset.barra || compra.textContent.trim());
  nombre.textContent = titulo.textContent;
  barra.append(nombre, compra.cloneNode(true));
  document.querySelector('main').after(barra);
  new IntersectionObserver(([entrada]) => {
    barra.hidden = entrada.isIntersecting || entrada.boundingClientRect.top > 0;
    document.documentElement.toggleAttribute('data-compra-fija', !barra.hidden);
  }).observe(compra);
})();

(() => {
  for (const layout of document.querySelectorAll('.catalogue-layout')) {
    let panel = layout.querySelector('[data-catalogue-refine]');
    if (!panel) continue;
    const mobile = matchMedia('(max-width:900px)'), toggle = layout.querySelector('[data-catalogue-refine-toggle]');
    toggle.disabled = false;
    layout.querySelector('[data-catalogue-mobile-sort]').disabled = false;
    const storageKey = 'catalogue-filters-folded';
    let folded = false;
    try { folded = localStorage.getItem(storageKey) === '1'; } catch {   }
    const fold = value => {
      folded = value; layout.classList.toggle('is-folded', value);
      layout.querySelector('[data-catalogue-fold]').setAttribute('aria-expanded', String(!value));
      try { localStorage.setItem(storageKey, value ? '1' : '0'); } catch {   }
    };
    const close = () => { if (panel.open) panel.close(); toggle.setAttribute('aria-expanded', 'false'); };
    const resize = () => {
      close();
      const tag = mobile.matches ? 'dialog' : 'div';
      if (panel.localName !== tag) {
        const next = document.createElement(tag);
        for (const attr of panel.attributes) if (attr.name !== 'open') next.setAttribute(attr.name, attr.value);
        next.append(...panel.childNodes); panel.replaceWith(next); panel = next;
      }
    };
    resize(); fold(folded); mobile.addEventListener('change', resize);
    toggle.addEventListener('click', () => { if (panel.open) close(); else { panel.showModal(); toggle.setAttribute('aria-expanded', 'true'); document.documentElement.setAttribute('data-filtros-abiertos', ''); } });
    layout.addEventListener('close', () => { toggle.setAttribute('aria-expanded', 'false'); document.documentElement.removeAttribute('data-filtros-abiertos'); }, true);
    layout.addEventListener('click', e => { if (mobile.matches && e.target === panel) { const r = panel.getBoundingClientRect(); if (e.clientY < r.top) close(); } });
    // Al plegar, el botón pulsado desaparece: el foco pasa al carril («Desplegar filtros») y no se cae al body (t21).
    layout.querySelector('[data-catalogue-fold]').addEventListener('click', () => { fold(true); layout.querySelector('[data-catalogue-unfold=""]')?.focus(); });
    // «Ver N libros» y «Aplicar filtros» hacen lo mismo en móvil: cierran el panel y dejan los resultados a la vista.
    const showResults = () => {
      close();
      const head = layout.querySelector('.catalogue-results-head') || document.querySelector('.catalogue-results-head');
      setTimeout(() => head?.scrollIntoView({block: 'start', behavior: 'smooth'}), 60);
    };
    layout.querySelector('[data-catalogue-apply]').addEventListener('click', showResults);
    layout.querySelector('form.catalogue-filters')?.addEventListener('submit', () => { if (mobile.matches) showResults(); });
    layout.querySelectorAll('[data-catalogue-unfold]').forEach(button => button.addEventListener('click', () => {
      fold(false);
      const key = button.dataset.catalogueUnfold;
      const group = key && panel.querySelector(`[data-facet-group="${key}"], [data-panel-section="${key}"]`);
      if (group) { group.open = true; group.querySelector('summary').focus(); }
      else panel.querySelector('[data-catalogue-fold]').focus();
    }));
    layout.querySelector('[data-catalogue-mobile-sort]').addEventListener('click', () => {
      const original = layout.querySelector('[data-filter="orden"], [data-index-filter="orden"]');
      if (!original) return;
      const sheet = document.createElement('dialog'), head = document.createElement('div'), title = document.createElement('h2'), select = original.cloneNode(true), done = document.createElement('button');
      sheet.className = 'catalogue-sort-sheet'; sheet.setAttribute('aria-label', 'Ordenar'); head.className = 'catalogue-sort-sheet__head';
      title.textContent = 'Ordenar'; done.textContent = '×'; done.type = 'button'; done.setAttribute('aria-label', 'Cerrar');
      for (const attr of ['id', 'name', 'form', 'data-filter', 'data-index-filter']) select.removeAttribute(attr);
      select.setAttribute('aria-label', 'Ordenar por'); select.value = original.value;
      // Elegir un orden cierra la hoja, lo aplica y lleva al inicio de los resultados (como «Filtrar»).
      select.addEventListener('change', () => {
        sheet.close();
        original.value = select.value; original.dispatchEvent(new Event('input',{bubbles:true})); original.dispatchEvent(new Event('change',{bubbles:true}));
        (layout.querySelector('.catalogue-results-head') || document.querySelector('.catalogue-results-head'))?.scrollIntoView({block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
      });
      done.addEventListener('click', () => sheet.close()); sheet.addEventListener('close', () => sheet.remove());
      head.append(title,done);
      sheet.append(head,select); layout.append(sheet); sheet.showModal();
    });
  }
})();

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

// <reglas-catalogo> Reglas puras del listado, UNA sola copia (23/12)
const catalogueRules = (() => {
  const pick = x => Array.isArray(x) ? x : x ? [x] : [];
  const exactDay = s => { if (!/^\d{4}-\d{2}-\d{2}$/.test(s || '')) return NaN; const t = Date.parse(s + 'T00:00:00Z'); return Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === s ? t : NaN; };
  const ageDays = (s, day) => (Date.parse(day + 'T00:00:00Z') - exactDay(s)) / 86400000;
  // «Novedades · 7 días»: fecha exacta entre hoy-6 y hoy; mes o año sueltos no cuentan.
  const inWeek = (s, day) => { const n = ageDays(s, day); return n >= 0 && n < 7; };
  // Fecha más temprana y más tardía posibles: día exacto, o el mes o el año enteros.
  const bounds = d => {
    const published = d.published, month = d.publishedMonth, year = d.year;
    return {
      lower: published || (month ? month + '-01' : year ? year + '-01-01' : ''),
      upper: published || (month ? new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5)), 0)).toISOString().slice(0, 10) : year ? year + '-12-31' : ''),
    };
  };
  // Fichas con varias ediciones (autor, sello): `data-dates` con todas; sin el atributo manda la fecha de la ficha.
  const dates = d => (d.dates || '').split(/\s+/).filter(x => Number.isFinite(exactDay(x))).sort();
  // Concursos (data-cierre, 27/12): lo que se ve por defecto son los abiertos y el conmutador añade los cerrados. Sin día
  // de cierre (próxima convocatoria) sigue abierto. Van del que cierra antes al que cierra después; los cerrados, detrás.
  const openCall = (d, day) => !d.cierre || d.cierre >= day;
  const byDeadline = (a, b, day) => {
    const x = openCall(a, day), y = openCall(b, day);
    if (x !== y) return x ? -1 : 1;
    if (!a.cierre || !b.cierre) return a.cierre ? -1 : b.cierre ? 1 : 0;
    return x ? a.cierre.localeCompare(b.cierre) : b.cierre.localeCompare(a.cierre);
  };
  const releasedBy = (d, day, ds = dates(d), lower = bounds(d).lower) => d.cierre !== undefined ? openCall(d, day) : d.dates === undefined ? !lower || lower <= day : !ds.length || ds.some(x => x <= day);
  const upcomingBy = (d, day, ds = dates(d), lower = bounds(d).lower) => d.cierre !== undefined ? !openCall(d, day) : d.dates === undefined ? Boolean(lower) && lower > day : ds.some(x => x > day);
  const freshBy = (d, day, ds = dates(d)) => d.dates === undefined ? inWeek(d.published, day) : ds.some(x => inWeek(x, day));
  // Vista: sin «estado», ya publicados; al buscar texto, todos. «Incluir próximamente» (#2577) pone estado=todos.
  const view = v => v.estado || (v.q && v.q.trim() ? 'todos' : 'publicados');
  // viewOk recibe las tres preguntas ya resueltas (el motor las memoiza por tarjeta); inView, sin memo, para los QA.
  const viewOk = (w, released, upcoming, fresh) => w === 'todos' || (w === 'novedades' ? fresh() : w === 'proximos' ? upcoming() : released());
  const inView = (d, v, day) => viewOk(view(v), () => releasedBy(d, day), () => upcomingBy(d, day), () => freshBy(d, day));
  // Portada provisional (data-no-cover): fuera del listado salvo al buscar por texto (#2582).
  const coverOk = (d, v) => d.noCover === undefined || Boolean(v.q);
  // Orden por precio de un formato: solo los libros con precio real en ese formato (#2617).
  const priceSortFormat = v => /^precio_/.test(v.orden || '') ? v.orden.slice(7) : '';
  const formatPrices = d => new Map((d.formatPrices || '').split(' ').filter(Boolean).map(x => x.split(':')).map(([f, c]) => [f, Number(c)]));
  const priceOf = (d, formats) => { const prices = [...formatPrices(d)].filter(([f]) => !formats.length || formats.includes(f)).map(([, c]) => c); return prices.length ? Math.min(...prices) : null; };
  const pricedForSort = (d, v) => { const f = priceSortFormat(v); return !f || priceOf(d, [f]) != null; };
  // Rutas de Amazon (tipo > gen > sub, y grande): un libro casa si UNA de sus rutas cumple a la vez todo lo marcado.
  const ROUTE_KEYS = ['tipo', 'gen', 'sub', 'grande'];
  const routeTable = data => data && data.names && Array.isArray(data.routes) ? data.routes.map(r => { const parts = String(r).split('|'), out = {}; ROUTE_KEYS.forEach((k, i) => { out[k] = (parts[i] || '').split(',').filter(Boolean).map(n => data.names[k]?.[Number(n)]?.[0]).filter(x => typeof x === 'string'); }); return out; }) : [];
  const routesOf = (d, table) => (d.rutas || '').split(' ').filter(Boolean).map(i => table[Number(i)]).filter(Boolean);
  const routeOk = (r, v, keys, without) => keys.every(k => { if (k === without) return true; const c = pick(v[k]); return !c.length || c.some(x => r[k].includes(x)); });
  const routesMatch = (routes, v, keys) => !keys.some(k => pick(v[k]).length) || routes.some(r => routeOk(r, v, keys));
  const routeValues = (routes, v, keys, k) => { const out = new Set(); for (const r of routes) if (routeOk(r, v, keys, k)) for (const x of r[k]) out.add(x); return out; };
  // Grupo: puede haber varios separados por espacios; el resto de casillas, en `categories`.
  const groups = d => (d.group || '').split(' ');
  const categories = d => (d.categories || '').split(' ');
  // Texto donde busca el buscador: `search` del índice o, sin él (índice v2, #2744), título, autor, editorial e ISBN.
  const searchSource = (d, isbn = '') => d.search || `${d.title} ${d.author} ${d.publisher || ''} ${d.isbn || isbn || ''}`;
  // «Quita lo que NO quieras ver» y el test (David, 02/01). `sin`: «comic» (todo el tipo), «novela:terror», «saga».
  // `solo`: «novela:fantasia» deja en novela solo eso, sin tocar los demás tipos. Signos: «:» y «@» miran el tipo de
  // libro de la ruta (@ son las edades, que se piden a la vez que el género); «>» el género.
  const picksMemo = new Map();
  const picks = (sin, solo) => {
    const key = (sin || '') + '\n' + (solo || '');
    let out = picksMemo.get(key);
    if (out) return out;
    out = {grupos: new Set(), saga: false, sin: [], solo: new Map()};
    const ficha = t => /^([a-z]+)([:@>])([a-z0-9-]+)$/.exec(t);
    for (const t of (sin || '').split('|')) {
      const m = ficha(t);
      if (m) out.sin.push({grupo: m[1], nivel: m[2] === '>' ? 'gen' : 'tipo', valor: m[3]});
      else if (t === 'saga') out.saga = true;
      else if (t) out.grupos.add(t);
    }
    for (const t of (solo || '').split('|')) {
      const m = ficha(t);
      if (!m) continue;
      const dims = out.solo.get(m[1]) || new Map(), dim = dims.get(m[2]) || {nivel: m[2] === '>' ? 'gen' : 'tipo', valores: new Set()};
      dim.valores.add(m[3]); dims.set(m[2], dim); out.solo.set(m[1], dims);
    }
    if (picksMemo.size > 200) picksMemo.clear();
    picksMemo.set(key, out);
    return out;
  };
  const picksOk = (d, v, routes) => {
    if (!v.sin && !v.solo) return true;
    const p = picks(v.sin, v.solo), own = groups(d);
    if (own.some(g => p.grupos.has(g))) return false;
    if (p.saga && categories(d).includes('de-saga')) return false;
    const tiene = (nivel, valor) => routes.some(r => r[nivel].includes(valor));
    if (p.sin.some(x => own.includes(x.grupo) && tiene(x.nivel, x.valor))) return false;
    return own.every(g => [...(p.solo.get(g)?.values() || [])].every(dim => [...dim.valores].some(x => tiene(dim.nivel, x))));
  };
  return {picks, picksOk, searchSource, byDeadline, pick, exactDay, ageDays, inWeek, bounds, dates, releasedBy, upcomingBy, freshBy, view, viewOk, inView, coverOk, priceSortFormat, formatPrices, priceOf, pricedForSort, ROUTE_KEYS, routeTable, routesOf, routeOk, routesMatch, routeValues, groups, categories};
})();
// </reglas-catalogo>

const readingOffers = (() => {
  const MAX_DAYS = 3, listeners = [];
  const madrid = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' });

  const api = { checked: null, pending: true };
  // El día de Madrid, una vez por minuto: formatearlo en cada llamada (una por descuento de cada tarjeta) era ~0,6 s de
  // CPU al hidratar con CPU 4x (26/12).
  let dayMinute = -1, dayMs = Number.NaN;
  const madridDay = () => { const minute = Math.floor(Date.now() / 60000); if (minute !== dayMinute) { dayMinute = minute; dayMs = Date.parse(madrid.format(new Date())); } return dayMs; };
  api.current = own => { const d = own || api.checked; return /^\d{4}-\d{2}-\d{2}$/.test(d || '') && (madridDay() - Date.parse(d)) / 864e5 <= MAX_DAYS; };
  api.prune = (scope = document) => { for (const badge of scope.querySelectorAll('.catalogue-format__off, .catalogue-format__papel')) badge.classList.toggle('is-current', api.current(badge.dataset.offerChecked)); };
  api.onChange = fn => listeners.push(fn);
  // Se avisa solo si ha cambiado el estado de las ofertas o el día de Madrid: avisar cada minuto volvía a filtrar y a
  // contar el catálogo entero con la página quieta (01/01).
  const state = () => `${api.pending}|${madridDay()}`; let told = state();
  const refresh = () => { api.prune(); const now = state(); if (now === told) return; told = now; for (const fn of listeners) fn(); };
  api.prune();
  fetch('/recomendaciones/ofertas-estado.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).then(p => { if (p?.schema_version === 1 && /^\d{4}-\d{2}-\d{2}$/.test(p.comprobado || '')) { api.checked = p.comprobado; } }).catch(() => {}).finally(() => { api.pending = false; refresh(); });
  window.addEventListener('pageshow', refresh); document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); }); setInterval(() => { if (!document.hidden) refresh(); }, 60000);
  return api;
})();
(async () => {
  // Portadas con margen propio (imagen casi cuadrada o apaisada)
  const markWideCover = img => { if (img.naturalWidth && img.naturalWidth / img.naturalHeight > 0.8) img.dataset.coverWide = ''; };
  document.addEventListener('load', e => { if (e.target.tagName === 'IMG' && e.target.closest('.catalogue-card__cover')) markWideCover(e.target); }, true);
  document.querySelectorAll('.catalogue-card__cover img').forEach(img => { if (img.complete) markWideCover(img); });
  const root = document.querySelector('[data-reading-catalogue]');
  const countLine = () => root.querySelector('[data-catalogue-count]'), gridBox = () => root.querySelector('.catalogue-grid');
  if (!root) return;

  const BASE = /^\/[a-z0-9/-]*\/$/.test(root.dataset.catalogueBase || '') ? root.dataset.catalogueBase : '/recomendaciones/';
  const NOUN = [root.dataset.nounOne || 'libro', root.dataset.nounMany || 'libros'];
  const HIDDEN_KEY = 'catalogo-sin';
  if (root.querySelector('[data-filter="sin"]') && location.pathname === BASE && !location.hash) {
    try {
      const kept = localStorage.getItem(HIDDEN_KEY);
      if (kept) history.replaceState(history.state, '', BASE + location.search + '#' + new URLSearchParams({sin: kept}));
    } catch {   }
  }
  const fmt = n => String(n).split('').map((c, i, a) => (i && (a.length - i) % 3 === 0 ? '.' : '') + c).join(''), noun = n => fmt(n) + ' ' + (n === 1 ? NOUN[0] : NOUN[1]);

  const staticNav = root.querySelector('[data-catalogue-static-pagination]');
  let staticFallback = false; // la descarga del catálogo falló: el paginador vuelve a ser el estático
  // Página 1 con filtros (QA-01, 21/12): el paginador estático llevaba a /pagina/N/, el listado completo sin filtros, y el total saltaba de la vista por defecto (sin Manuales) al catálogo entero
  if (staticNav && !/^(ebook|audiolibro)$/.test(root.dataset.catalogueFormatPage || '') && location.pathname === BASE && root.querySelector('[data-catalogue-filters]')) {
    const goPage = n => {
      const hash = new URLSearchParams(location.hash.slice(1));
      if (n > 1) hash.set('pagina', String(n)); else hash.delete('pagina');
      location.hash = hash.toString();
      // Como el paginador que dibuja el JS: subir al título del listado. Sin esto, tocar «Siguiente» al pie dejaba la
      // vista abajo del todo, lejos de la página nueva (recorrido móvil, 23/12).
      const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]');
      if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'start'}); }
    };
    staticNav.addEventListener('click', event => {
      const link = event.target.closest?.('a[href]');
      if (staticFallback || !link || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const url = new URL(link.href, location.href), m = url.pathname.slice(BASE.length).match(/^pagina\/([1-9]\d*)\/$/);
      if (url.origin !== location.origin || !(m || url.pathname === BASE)) return;
      event.preventDefault(); goPage(m ? Number(m[1]) : 1);
    }, true);
    staticNav.addEventListener('submit', event => {
      const jump = event.target.closest?.('form[data-catalogue-jump]');
      if (staticFallback || !jump) return;
      event.preventDefault(); event.stopImmediatePropagation();
      const input = jump.querySelector('input'), raw = input?.value.trim() || '';
      goPage(/^\d+$/.test(raw) ? Math.max(1, Number(raw)) : 1);
    }, true);
  }

  // Vista Kindle o Audiolibros (/recomendaciones/kindle/, 20/12): sus tarjetas son un subconjunto del catálogo, así que
  // la hidratación lee todas las páginas, también la primera (BASE), y conserva las tarjetas ya pintadas.
  const MODE_KEYS = ['', 'ebook', 'audiolibro', 'pantalla:con-adaptacion', 'pantalla:con-banda-sonora'];
  // «En Prime Video» fue un filtro aparte hasta el 01/01: sus enlaces guardados abren el que queda.
  const oldFilter = () => { const now = location.href.replace(/([#&?])pantalla=en-prime-video/g, '$1pantalla=con-adaptacion'); if (now !== location.href) history.replaceState(history.state, '', now); };
  oldFilter();
  const formatPage = MODE_KEYS.includes(root.dataset.catalogueFormatPage) ? root.dataset.catalogueFormatPage : '';
  // Índices de autores y sellos (26/12): sus datos llegan en indice-<hub>.json (build-reading-catalogue.py, hub_index_files)
  // y no en las 80 páginas del índice; si el JSON falla, se leen las páginas como antes.
  const HUB = /^(autores|editoriales|sagas|traductores|ilustradores|narradores|actores|directores|musicos|pantalla)$/.test(root.dataset.catalogueHub || '') ? root.dataset.catalogueHub : '';
  const hubFetch = part => fetch(`/recomendaciones/indice-${HUB}${part}.json?v=${encodeURIComponent(root.dataset.catalogueVersion || '')}`, { signal: AbortSignal.timeout(30000) })
    .then(response => { if (!response.ok) throw new Error('Hub index unavailable'); return response.json(); });
  const pageCount = Number.parseInt(staticNav?.dataset.cataloguePageCount || (formatPage && root.dataset.cataloguePageCount) || '', 10);
  const continuation = pageCount > 1 || (formatPage && pageCount > 0)
    ? Array.from({length: formatPage ? pageCount : pageCount - 1}, (_, i) => ({href: formatPage && !i ? BASE : `${BASE.slice(0, -1)}/pagina/${i + (formatPage ? 1 : 2)}/`}))
    : [...new Map([...(staticNav?.querySelectorAll('a[data-catalogue-page]') || [])].map(a => [a.href, a])).values()];

  // Con filtros en la dirección (recargar, volver atrás, un enlace compartido) la lista del HTML no es la pedida: se atenúa
  // desde ya. Se veía el catálogo entero como si fuera el resultado durante todo el arranque (26/12).
  // Los filtros también llegan en ?q= (el buscador de la cabecera, Google): solo cuentan los nombres de filtro, no un utm_source (28/12).
  const askedFor = new URLSearchParams(location.hash.slice(1));
  if (location.search) {
    const names = new Set([...root.querySelectorAll('[data-filter], [data-facet]')].map(f => f.dataset.filter || f.dataset.facet));
    for (const [k, value] of new URLSearchParams(location.search)) if (names.has(k)) askedFor.append(k, value);
  }
  const asked = continuation.length > 0 && [...askedFor.values()].some(Boolean);
  if (asked) root.classList.add('catalogue-is-loading');
  // La fila de filtros aplicados guarda su sitio desde ya: al aparecer empujaba 50 px las tarjetas ya pintadas (recarga en móvil, 28/12).
  const chipRow = root.querySelector('[data-catalogue-active]');
  if (asked && chipRow && [...askedFor].some(([k, value]) => value && !['pagina', 'orden', 'tipo', 'gen', 'sub', 'grande'].includes(k))) chipRow.hidden = false;

  const MARK = '<li class="catalogue-card" data-catalogue-book';
  const decode = s => s.replace(/&(?:#x([0-9a-f]+)|#(\d+)|(amp|lt|gt|quot|apos));/gi, (m, hex, dec, name) => hex ? String.fromCodePoint(parseInt(hex, 16)) : dec ? String.fromCodePoint(Number(dec)) : ({amp: '&', lt: '<', gt: '>', quot: '"', apos: "'"})[name.toLowerCase()]);
  const splitCards = text => {
    const start = text.indexOf('<ul class="catalogue-grid">'), nav = text.indexOf('data-catalogue-static-pagination', start), end = text.lastIndexOf('</ul>', nav);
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
    if (url.origin !== location.origin || !((formatPage && url.pathname === BASE) || url.pathname.startsWith(BASE + 'pagina/') && /^[1-9]\d*\/$/.test(url.pathname.slice(BASE.length + 7))) || url.search || url.hash) throw new Error('Invalid catalogue page');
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
  // En móvil «Filtrar» abre un diálogo: no se recarga con él abierto.
  // La recarga espera a que se cierre; el estado elegido ya viaja en el hash.
  let reloadPending = false;
  const reloadWhenPanelClosed = () => {
    reloadPending = true;
    const panel = () => document.querySelector('[data-catalogue-refine]');
    if (!panel()?.open) { location.reload(); return; }
    document.addEventListener('close', function again() { if (!panel()?.open) { document.removeEventListener('close', again, true); location.reload(); } }, true);
  };
  // Último recurso si no se consigue la versión nueva sin recargar: una sola recarga; true = recargando.
  const reloadOnce = version => {
    const target = String(version);
    let retry = false;
    try { retry = sessionStorage.getItem('catalogue-reload') !== target; sessionStorage.setItem('catalogue-reload', target); } catch {   }
    if (retry) { try { sessionStorage.setItem('catalogue-hydrate', '1'); } catch {   } if (touched || !location.hash.slice(1)) { const pending = stateHash(values()); if (pending.size) history.replaceState(null, '', location.pathname + '#' + pending); } reloadWhenPanelClosed(); return true; }
    throw new Error('Catalogue changed');
  };
  // <version-nueva> La web se publica varias veces al día y una página ya abierta (o el HTML a medio propagar) se encuentra
  // datos de otra versión. Antes se recargaba con el filtro recién pulsado: la lista se iba, volvía sin filtrar y otra vez a
  // empezar (David, 29/12). Ahora se baja el HTML nuevo por detrás y se cambian los datos sin tocar la página ni lo marcado.
  const pause = ms => new Promise(done => setTimeout(done, ms));
  const PAGE = location.pathname; // la del documento abierto: «Kindle» o «Audiolibros» cambian luego la dirección
  let seed = null, syncing = null, syncs = 0;
  const adoptVersion = async () => {
    const response = await fetch(PAGE, { cache: 'no-cache', signal: AbortSignal.timeout(20000) });
    if (!response.ok) return false;
    const next = new DOMParser().parseFromString(await response.text(), 'text/html').querySelector('[data-reading-catalogue]');
    const version = next?.dataset.catalogueVersion;
    if (!version || version === root.dataset.catalogueVersion || next.dataset.catalogueHub !== root.dataset.catalogueHub) return false;
    const routes = JSON.parse(next.querySelector('script[data-catalogue-routes]')?.textContent || 'null');
    if (routeData && !(routes?.names && Array.isArray(routes.routes))) return false;
    Object.assign(root.dataset, next.dataset);
    seed = [...next.querySelectorAll('[data-catalogue-book]')].map(el => cardFromElement(document.importNode(el, true)));
    if (routeData) adoptRoutes(routes);
    early = restCols = restJob = restAdd = textsJob = shardOf = null;
    shardCache.clear(); pageCache.clear();
    return true;
  };
  // Lee datos y, si son de otra versión que la página, se pone al día y vuelve a leer; unos segundos de margen porque el HTML
  // y los datos no llegan a la vez a todos los servidores de Cloudflare.
  const readCurrent = async read => {
    let data = await read();
    for (let n = 0; data && data.version !== root.dataset.catalogueVersion && n < 4; n++) {
      if (n) await pause(n * 500);
      await adoptVersion().catch(() => false);
      if (data.version !== root.dataset.catalogueVersion) data = await read();
    }
    return data;
  };
  // Con el catálogo ya en marcha: se prepara la versión nueva y se repinta lo que esté marcado en ese momento.
  const resync = version => syncing || (syncing = (async () => {
    if (++syncs > 3) throw new Error('Catalogue changed');
    if (syncs > 1) await pause(syncs * 1000);
    early = null;
    if (!await hydrate()) throw new Error('Catalogue changed');
    indexCards(fullCards); pruneOffers(); adoptMarket(); renderNovelty(); renderMarket();
  })().catch(() => { try { reloadOnce(version); } catch {   } }).finally(() => { syncing = null; setBusy('version', false); if (ready) apply(false); }));
  // Datos de otra versión al pedir algo suelto (textos, resto del índice, tarjetas). Antes de hidratar no hay nada que
  // hacer: hydrate ya se pone al día por su cuenta.
  const stale = version => { if (hydrated) resync(version); throw new Error('Catalogue changed'); };
  // </version-nueva>
  // Formato 2 (23/12, encode_catalogue_index): por columnas, con diccionario en las repetidas y book-id 0 = «isbn-» + ISBN.
  // Se deshace aquí a las filas de texto del formato 1, así el resto del script no cambia.
  const decodeIndex = data => {
    if (data?.schema_version !== 2) return data;
    const cols = data.cols, dict = data.dict || {}, columns = data.columns || {}, total = data.total;
    if (!Array.isArray(cols) || !Number.isSafeInteger(total) || total < 0 || !cols.every(col => Array.isArray(columns[col]) && columns[col].length === total)) return null;
    const isbn = cols.indexOf('isbn');
    const rows = new Array(total);
    for (let i = 0; i < total; i++) {
      const row = new Array(cols.length);
      for (let c = 0; c < cols.length; c++) { const v = columns[cols[c]][i]; row[c] = Array.isArray(dict[cols[c]]) ? dict[cols[c]][v] ?? '' : v; }
      if (row[0] === 0 && isbn >= 0) row[0] = 'isbn-' + row[isbn];
      rows[i] = row;
    }
    return {schema_version: 1, version: data.version, total, page_size: data.page_size, cols, rows, rest: data.rest};
  };
  // Índice compacto (recomendaciones/indice-catalogo.json): atributos de todas las tarjetas.
  const warmed = new Map();
  const fetchIndex = (path, early = false) => {
    const url = new URL(root.dataset.catalogueIndex, location.href);
    if (url.origin !== location.origin || url.pathname !== '/recomendaciones/indice-catalogo.json' || url.hash || !/^(\?v=[0-9a-f]{1,32})?$/.test(url.search)) throw new Error('Invalid catalogue index');
    const indexVersion = /^\?v=([0-9a-f]{1,32})$/.exec(url.search)?.[1];
    // Ruta fija más la versión ya validada: nada del atributo llega tal cual a fetch.
    const ask = priority => fetch(path + (indexVersion ? '?v=' + encodeURIComponent(indexVersion) : ''), { priority, signal: AbortSignal.timeout(30000) }).then(response => {
      if (!response.ok) throw new Error('Catalogue index unavailable');
      return response;
    });
    if (early) { if (!warmed.has(path)) { const job = ask('low').then(r => r.blob()); job.catch(() => warmed.delete(path)); warmed.set(path, job); } return null; }
    const job = warmed.get(path); warmed.delete(path);
    return job ? job.then(blob => new Response(blob), () => ask('auto')) : ask('auto');
  };
  // El índice se baja y se lee en reposo, con la página ya cargada (26/12)
  let early = null;
  const VIEW_PATH = '/recomendaciones/indice-catalogo-vista.json', REST_PATH = '/recomendaciones/indice-catalogo-resto.json', TEXTS_PATH = '/recomendaciones/indice-textos.json';
  const isView = data => Array.isArray(data.rest) && data.rest.length && data.rest.every(col => /^[a-z][a-z-]*$/.test(col) && !data.cols.includes(col));
  const isCurrent = data => data.version === root.dataset.catalogueVersion && data.rows.length === Number(root.dataset.catalogueTotal);
  // Con texto en el enlace, el de los textos va a la vez: pedido tras leer el índice sumaba segundo y medio (28/12).
  if (asked && root.dataset.catalogueIndex) try { for (const path of [VIEW_PATH, REST_PATH, ...(askedFor.get('q')?.trim() ? [TEXTS_PATH] : [])]) fetchIndex(path, true); } catch {   }
  const warmIndex = () => {
    try { for (const path of [VIEW_PATH, REST_PATH]) fetchIndex(path, true); } catch { return; }
    if (early || navigator.deviceMemory < 2) return;
    early = (async () => {
      const data = await readIndex(undefined, VIEW_PATH);
      if (!isView(data) || !isCurrent(data)) return null;
      await yieldTask();
      const out = {data, parts: await cardsFromIndex(data, formatPage ? 0 : data.page_size), joined: false};
      out.rest = (async () => {
        const rest = decodeIndex(await (await fetchIndex(REST_PATH)).json());
        if (!isCurrent(rest) || rest.cols.join(' ') !== data.rest.join(' ')) return null;
        const keys = rest.cols.map(camel);
        await inSlices(out.parts, card => { const row = rest.rows[card.row]; for (let c = 0; c < keys.length; c++) if (row[c] !== '') card.dataset[keys[c]] = String(row[c]); });
        out.joined = true;
        return rest;
      })().catch(() => null);
      return out;
    })().catch(() => null);
  };
  const readIndex = async (beforeParse = () => Promise.resolve(), path = '/recomendaciones/indice-catalogo.json') => {
    const response = await fetchIndex(path);
    // Leer el JSON (4 MB) y deshacer sus columnas son dos tareas largas: entre ellas se cede el hilo para que un toque
    // o un frame no esperen a las dos seguidas.
    await beforeParse();
    const raw = await response.json();
    await yieldTask();
    const data = decodeIndex(raw);
    if (data?.schema_version !== 1 || !Array.isArray(data.cols) || !Array.isArray(data.rows) || !Number.isSafeInteger(data.page_size) || data.page_size < 1 || !data.cols.includes('book-id') || !data.cols.every(col => /^[a-z][a-z-]*$/.test(col))) throw new Error('Invalid catalogue index');
    return data;
  };
  // Título, autor y editorial van en otro fichero (24/12): solo los usa el buscador y eran tres cuartos de la descarga del
  // primer filtro. Se piden tras el primer resultado, al entrar en el buscador o si el enlace ya trae texto.
  let textsMissing = false, textsJob = null;
  const readTexts = () => textsJob || (textsJob = (async () => {
    const data = decodeIndex(HUB ? await hubFetch('-textos').catch(() => hubFetch('-textos')) : await (await fetchIndex(TEXTS_PATH).catch(() => fetchIndex(TEXTS_PATH))).json());
    if (!data || !Array.isArray(data.rows) || !data.cols.every(col => (HUB ? ['search'] : ['title', 'author', 'publisher']).includes(col))) throw new Error('Invalid catalogue texts');
    if (data.version !== root.dataset.catalogueVersion || data.rows.length !== Number(root.dataset.catalogueTotal)) stale(data.version);
    return data;
  })().catch(error => { textsJob = null; throw error; }));
  const addTexts = async () => {
    if (!textsMissing) return;
    const {cols, rows} = await readTexts();
    await inSlices(fullCards, card => {
      if (card.row < 0) return;
      // En autores y sellos el fichero trae lo que `data-search` lleva tras el nombre.
      cols.forEach((col, i) => { const raw = rows[card.row][i]; if (raw === '') return; const text = col === 'search' ? card.dataset.title + ' ' + raw : String(raw); card.dataset[col] = text; if (card.el) card.el.setAttribute('data-' + col, text); });
      card.search = card.compact = card.fieldWords = undefined;
    });
    textsMissing = false; setHaystack(null);
  };
  // Índice en dos (26/12): la «vista» (indice-catalogo-vista.json) trae lo justo para saber qué libros van en cualquier pestaña, en qué orden y cuántos son
  let restCols = null, restJob = null, restAdd = null;
  const readRest = () => restJob || (restJob = (async () => {
    const ahead = await (await early)?.rest;
    let data = ahead || decodeIndex(await (await fetchIndex(REST_PATH).catch(() => fetchIndex(REST_PATH))).json());
    if (data && data.version !== root.dataset.catalogueVersion) data = decodeIndex(await (await fetchIndex(REST_PATH)).json());
    if (!data || !Array.isArray(data.rows) || data.cols.join(' ') !== restCols.join(' ')) throw new Error('Invalid catalogue rest');
    if (data.version !== root.dataset.catalogueVersion || data.rows.length !== Number(root.dataset.catalogueTotal)) stale(data.version);
    return data;
  })().catch(error => { restJob = null; throw error; }));
  const addRest = () => !restCols ? Promise.resolve() : restAdd || (restAdd = (async () => {
    const {cols, rows} = await readRest();
    // Lo memorizado que sale de estas columnas se olvida; fechas y vista (de la vista) siguen valiendo.
    const keys = cols.map(camel), fromRest = ['cats', 'groups', 'routes', 'groupSet', 'catSet', ...ROUTE_KEYS.map(k => 'route_' + k)];
    await inSlices(fullCards, card => {
      if (card.row < 0) return;
      const row = rows[card.row], m = card.memo;
      for (let c = 0; c < keys.length; c++) { if (row[c] === '') continue; card.dataset[keys[c]] = String(row[c]); if (card.el) card.el.setAttribute('data-' + cols[c], row[c]); }
      if (m) for (const k of fromRest) if (m[k] !== undefined) m[k] = undefined;
    });
    restCols = null; facetCache = null; paintedKey = '';
    hasDiscounts = hasDiscounts || cards.some(card => card.dataset.formatDiscounts);
    renderMarket();
    await yieldTask();
  })().catch(error => { restAdd = null; throw error; }));
  // Lo que la vista no trae: cualquier casilla o campo marcado salvo estado, texto, fechas y formato, y los órdenes que no
  // sean por fecha o por el mercado (ventas, valoración).
  const VIEW_KEYS = new Set(['estado', 'q', 'desde', 'hasta', 'formato']), VIEW_ORDERS = new Set(['', 'editorial', 'fecha_desc', 'fecha_asc', 'ventas', 'valoracion_desc']);
  const needsRest = v => Object.entries(v).some(([k, x]) => k === 'orden' ? !VIEW_ORDERS.has(x || '') : !VIEW_KEYS.has(k) && pick(x).length > 0);
  // Cada libro es un registro; el <li> solo se crea para los de la página visible.
  const camel = name => name.replace(/-([a-z])/g, (m, c) => c.toUpperCase());
  class Card {
    constructor(dataset, el = null, attrs = null) { this.dataset = dataset; this.el = el; this.attrs = attrs; this.isbn = ''; this.order = 0; this.row = -1; this.memo = null; }
  }
  const cardFromElement = el => { const card = new Card(el.dataset, el); card.isbn = el.querySelector('[data-isbn]')?.dataset.isbn || ''; return card; };
  const dress = (el, dataset) => { for (const key in dataset) el.setAttribute('data-' + key.replace(/[A-Z]/g, c => '-' + c.toLowerCase()), dataset[key]); };
  const elementOf = card => {
    if (card.el) return card.el;
    const el = document.createElement('li');
    if (card.attrs) for (const [name, value] of card.attrs) el.setAttribute(name, value);
    else {
      el.className = 'catalogue-card'; el.setAttribute('data-catalogue-book', ''); el.setAttribute('data-card', 'libro');
      dress(el, card.dataset);
    }
    return card.el = el;
  };
  // A trozos (inSlices): las 26.000 de una vez eran otra tarea larga justo después de leer el índice.
  const cardsFromIndex = async (data, start = data.page_size) => {
    const keys = data.cols.map(camel), rows = data.rows.slice(start), out = new Array(rows.length);
    await inSlices(rows, (row, k) => {
      const dataset = {};
      for (let c = 0; c < keys.length; c++) if (row[c] !== '') dataset[keys[c]] = keys[c] === 'noCover' ? '' : String(row[c]);
      const card = new Card(dataset); card.row = k + start;
      lazyCards.set(card, {page: Math.floor((k + start) / data.page_size) + 1});
      out[k] = card;
    });
    return out;
  };
  // El HTML de una tarjeta se pide a su página estática solo al pintarla.
  const pageCache = new Map();
  const pageHtml = page => {
    let job = pageCache.get(page);
    if (!job) {
      job = readPage({href: formatPage && page === 1 ? BASE : `${BASE.slice(0, -1)}/pagina/${page}/`}).then(result => {
        if (result.version !== root.dataset.catalogueVersion) stale(result.version);
        return new Map(result.cards.map(({attrs, html}) => [attrs.find(([name]) => name === 'data-book-id')?.[1], html]));
      });
      job.catch(() => pageCache.delete(page));
      pageCache.set(page, job);
    }
    return job;
  };
  // Tarjetas por género (26/12): cada fichero de /recomendaciones/tarjetas/ lleva unas pocas tarjetas de la misma categoría
  let shardOf = null;
  const shards = () => {
    const size = Number(root.dataset.catalogueTarjetas);
    // Autores y sellos: ficheros de `size` tarjetas seguidas, en el orden del índice.
    if (root.dataset.catalogueHub && !shardOf && fullCards && size > 0) { shardOf = new Map(); for (const card of fullCards) if (card.row >= 0) shardOf.set(card, Math.floor(card.row / size)); }
    if (shardOf || restCols || !fullCards || !(size > 0) || !routeData) return shardOf;
    // La primera ruta se repite en miles de libros: se descompone una vez (31/12).
    const groups = new Map(), byRoute = new Map(); let next = 0; shardOf = new Map();
    for (const card of fullCards) {
      const first = parseInt(card.dataset.rutas, 10);
      let group = byRoute.get(first);
      if (!group) {
        const parts = String(routeData.routes[first] ?? '').split('|'), key = [parts[0], parts[1], parts[3]].join('|');
        group = groups.get(key); if (!group) groups.set(key, group = {n: 0, id: 0});
        byRoute.set(first, group);
      }
      if (group.n % size === 0) group.id = next++;
      group.n++; shardOf.set(card, group.id);
    }
    return shardOf;
  };
  const shardCache = new Map();
  const shardHtml = (id, priority) => {
    let job = shardCache.get(id);
    if (!job) {
      job = fetch('/recomendaciones/tarjetas/' + (HUB ? HUB + '-' : '') + id + '.json?v=' + encodeURIComponent(root.dataset.catalogueVersion), { priority, signal: AbortSignal.timeout(20000) })
        .then(r => { if (!r.ok) throw new Error('Cards unavailable'); return r.json(); })
        .then(data => { if (data?.version !== root.dataset.catalogueVersion) stale(data?.version); return new Map(Object.entries(data.tarjetas)); });
      job.catch(() => shardCache.delete(id));
      shardCache.set(id, job);
    }
    return job;
  };
  // Un solo aviso de carga con sus motivos (26/12): cada paso ponía y quitaba el suyo y la lista se apagaba, se encendía
  // sin filtrar y se volvía a apagar.
  const busy = new Set();
  const setBusy = (why, on) => {
    if (on) busy.add(why); else busy.delete(why);
    const grid = gridBox();
    root.classList.toggle('catalogue-is-loading', busy.size > 0);
    if (busy.size) grid?.setAttribute('aria-busy', 'true'); else grid?.removeAttribute('aria-busy');
  };
  const lazyCards = new WeakMap();
  let paintJob = 0, paintDone = Promise.resolve(), fullCards = null;
  const hydrate = async (beforeParse = () => Promise.resolve()) => {


    try {
      let parts = null, data = null, ahead = null;
      if (root.dataset.catalogueIndex) {
        // Sin la vista (o con una que no se entiende) se lee el índice entero, como antes.
        const read = async () => {
          let out = null; ahead = await early;
          try { out = ahead ? ahead.data : await readIndex(beforeParse, VIEW_PATH); if (!isView(out)) out = null; } catch { out = null; }
          if (!out) { try { out = await readIndex(beforeParse); } catch { out = null; } }
          return out;
        };
        data = await readCurrent(read);
      }
      // Sin forma de ponerse al día se recarga una vez con lo ya elegido; si ya se recargó, se lee de las páginas.
      if (data && data.version !== root.dataset.catalogueVersion) { try { if (reloadOnce(data.version)) return false; } catch {   } }
      const original = () => seed || cards;
      // Un índice de otra versión o total no se usa: se lee de las páginas.
      if (data && (data.version !== root.dataset.catalogueVersion || data.rows.length !== Number(root.dataset.catalogueTotal) || (!formatPage && original().length !== Math.min(data.page_size, data.rows.length)))) data = null;
      if (data) {
        await yieldTask();
        parts = ahead ? ahead.parts : await cardsFromIndex(data, formatPage ? 0 : data.page_size);
        textsMissing = !data.cols.includes('title');
        restCols = ahead?.joined ? null : data.rest || null;
      }
      if (!data && HUB) {
        // Con texto buscado los textos se piden a la vez que el índice.
        if (root.querySelector('[data-filter="q"]')?.value.trim() || new URLSearchParams(location.hash.slice(1)).get('q')?.trim()) readTexts().catch(() => {});
        try {
          const hub = await readCurrent(async () => decodeIndex(await hubFetch('')));
          if (hub?.schema_version !== 1 || !Array.isArray(hub.rows) || hub.version !== root.dataset.catalogueVersion || hub.rows.length !== Number(root.dataset.catalogueTotal) || original().length !== Math.min(hub.page_size, hub.rows.length) || !hub.cols.includes('book-id') || !hub.cols.every(col => /^[a-z][a-z-]*$/.test(col))) throw new Error('Invalid hub index');
          await yieldTask();
          parts = await cardsFromIndex(hub, hub.page_size);
          textsMissing = true;
        } catch { parts = null; }
      }
      if (!data && !parts) {
        const pages = await Promise.all(continuation.map(link => readPage(link)));
        const other = pages.find(page => page.version !== root.dataset.catalogueVersion);
        if (other && reloadOnce(other.version)) return false;
        parts = pages.flatMap(page => page.cards).map(({attrs, html}) => {
          const dataset = {};
          for (const [name, value] of attrs) if (name.startsWith('data-')) dataset[camel(name.slice(5))] = value;
          const card = new Card(dataset, null, attrs);
          lazyCards.set(card, html);
          return card;
        });
      }
      try { sessionStorage.removeItem('catalogue-reload'); } catch {   }
      const first = original();
      if (formatPage) {
        // Vista de formato: el catálogo entero llega leído; las tarjetas ya pintadas sustituyen a las suyas.
        const shown = new Map(first.map(card => [card.dataset.bookId, card]));
        parts = parts.map(card => shown.get(card.dataset.bookId) || card);
        const ids = new Set(parts.map(card => card.dataset.bookId));
        if (ids.has(undefined) || ids.size !== parts.length || ids.size !== Number(root.dataset.catalogueTotal) || first.some(card => !ids.has(card.dataset.bookId))) throw new Error('Incomplete catalogue');
        fullCards = parts;
      } else {
        const ids = new Set([...first, ...parts].map(card => card.dataset.bookId));
        if (ids.has(undefined) || ids.size !== first.length + parts.length || ids.size !== Number(root.dataset.catalogueTotal)) throw new Error('Incomplete catalogue');
        fullCards = [...first, ...parts];
      }
      seed = null;
      if (tapCards.size) for (const card of fullCards) { const li = card.el ? null : tapCards.get(card.dataset.bookId); if (li) { card.el = li; dress(li, card.dataset); if (li.firstChild) lazyCards.delete(card); } }
      first.slice(pageSize).forEach(card => { card.el.hidden = true; });
    } catch {
      cards.forEach(card => { card.el.hidden = false; });
      staticFallback = true;
      const count = countLine();
      if (count) count.textContent = 'No se pudo preparar la búsqueda completa. Puedes recorrer las páginas del catálogo.';
      return false;
    }
    if (staticNav) { staticNav.hidden = true; staticNav.classList.remove('catalogue-pagination'); }
    return true;
  };
  if (!continuation.length && staticNav) { staticNav.hidden = true; staticNav.classList.remove('catalogue-pagination'); }
  const FACET_SEARCH_FROM = 8;
  // toLowerCase y un solo reemplazo de comas y espacios (24/12): mismo resultado que toLocaleLowerCase('es') (el español
  // no tiene reglas propias de minúsculas) y ~40 % menos al normalizar las 26.000 tarjetas en la primera búsqueda.
  const normalize = s => (/^[\x00-\x7f]*$/.test(s) ? s : s.normalize('NFD').replace(/[\u0300-\u036f]/g, '')).toLowerCase().replace(/[,\s]+/g, ' ').trim();

  const compact = s => normalize(s).replace(/[^\p{L}\p{N}]+/gu, '');

  const searchQuery = raw => {
    // Etiquetas HTML pegadas («<b>quijote</b>») no son parte del título; los términos que son solo símbolos
    // (emoji, «&», «·») no están en el índice y vaciaban la búsqueda si había otra palabra.
    const s = raw.replace(/<\/?[a-z][^<>]*>/gi, ' ');
    const candidate = s.trim().replace(/^ISBN(?:-13)?\s*:?\s*/i, '');
    if (/^97[89](?:[\s-]*\d){10}$/.test(candidate)) return candidate.replace(/[\s-]/g, '');

    const terms = normalize(s).split(' ');
    const words = terms.filter(w => /[\p{L}\p{N}]/u.test(w));
    return (words.length ? words : terms).map(w => /^97[89](?:-?\d)+-?$/.test(w) ? w.replace(/-/g, '') : w).join(' ');
  };
  const form = root.querySelector('[data-catalogue-filters]');
  let cards, hasDiscounts;
  const sourceOf = card => catalogueRules.searchSource(card.dataset, card.isbn);
  const searchOf = card => card.search ?? (card.search = normalize(sourceOf(card)));
  // Relevancia (19/12, David): «alana» debe traer primero a la autora Alana, no títulos con «catalana».
  // Palabra exacta > inicio de palabra; el autor pesa más que el título y este más que la editorial.
  const NO_WORD = /[^\p{L}\p{N}]+/u;
  const wordsOf = s => normalize(s || '').split(NO_WORD).filter(Boolean);
  // Autores y editoriales se repiten de un libro a otro: sus palabras se sacan una vez por nombre (30/12).
  const nameWords = new Map(), wordsOfName = (s = '') => { let words = nameWords.get(s); if (!words) nameWords.set(s, words = wordsOf(s)); return words; };
  const fieldWords = card => card.fieldWords ?? (card.fieldWords = [wordsOfName(card.dataset.author), wordsOf(card.dataset.title), wordsOfName(card.dataset.publisher)]);
  const FIELD_WEIGHT = [3, 2, 1];
  // Título sin subtítulo ni colección: buscarlo entero («la asistenta») va antes que otro que empieza igual (25/12).
  const titleHead = card => card.titleHead ?? (card.titleHead = wordsOf((card.dataset.title || '').split(/[:(.|]/)[0]).join(' '));
  // El artículo o el «don» del principio no aleja el título: «quijote» es «Don Quijote de la Mancha» antes que «Cómo leer El Quijote» (31/12).
  const LEADING = /^(?:el|la|los|las|lo|un|una|unos|unas|don|dona) /;
  const askedOf = terms => wordsOf(terms.map(([term]) => term).join(' ')).join(' ');
  // «harry potter», «minecraft»: cuando muchos títulos empiezan por lo buscado es una serie o una marca, y «Harry Potter: Artefactos…»
  // no es más exacto que «Harry Potter y la piedra filosofal». Ahí solo cuenta el título entero y decide el orden del catálogo (01/01).
  const SERIES_MIN = 10;
  const startsAsked = (title, asked) => (title + ' ').startsWith(asked + ' ') || (title.replace(LEADING, '') + ' ').startsWith(asked + ' ');
  const isSeries = (cards, asked) => { let n = 0; return !!asked && cards.some(card => startsAsked(fieldWords(card)[1].join(' '), asked) && ++n >= SERIES_MIN); };
  const relevance = (card, terms, raw = [], fuzzy = false, asked = askedOf(terms), series = false) => {
    let score = 0;
    const fieldsOfCard = fieldWords(card), long = terms.some(([term]) => term.length > 2);
    for (const [term, flat] of terms) {
      if (long && term.length <= 2) continue;  // «el», «la», «de» no ordenan: «Malaclypse El Joven» salía antes que El Principito
      let best = 0;
      // Con erratas, la palabra parecida («alanna» → Alana) también puntúa, con el peso de su campo; a un solo cambio, más («principto» → Principito antes que Príncipe).
      const max = fuzzy ? fuzzyMax(term) : 0;
      fieldsOfCard.forEach((words, i) => { for (const w of words) { const s = w === term || w === flat ? 4 : w.startsWith(term) || (flat && w.startsWith(flat)) ? 2 : max && nearTerm(term, w, max) ? (nearWord(term, w, 1) ? 1.5 : 1) : 0; if (s * FIELD_WEIGHT[i] > best) best = s * FIELD_WEIGHT[i]; } });
      score += best;
    }
    // «harry poter» es «Harry Potter», no un Harry que escribió «Hierro y poder»: con erratas manda tenerlo todo seguido en un campo (02/01).
    if (fuzzy && terms[1] && fieldsOfCard.some(words => words.some((_, at) => terms.every(([term], k) => nearWord(term, words[at + k] || '', fuzzyMax(term)))))) score += 9;
    // El título sin subtítulo solo se mira si el título entero, con o sin su artículo, ya empieza por lo buscado.
    const title = asked && fieldsOfCard[1].join(' ');
    if (title && startsAsked(title, asked)) {
      const head = titleHead(card), whole = title === asked || title.replace(LEADING, '') === asked;
      score += !startsAsked(head, asked) ? 0 : series && !whole ? 2 : (head === asked ? 6 : head.replace(LEADING, '') === asked ? 5 : 2) + (whole ? 1 : 0);
    }
    // Desempate: la palabra escrita tal cual (con su ñ o su tilde) en el autor o el título va antes que la que solo casa al plegar acentos.
    const own = raw.length ? `${card.dataset.author || ''} ${card.dataset.title || ''}` : '', written = w => w.length >= 3 && raw.includes(w);
    if (own && (/^[\x00-\x7f]*$/.test(own) ? fieldsOfCard[0].some(written) || fieldsOfCard[1].some(written) : own.toLocaleLowerCase('es').split(NO_WORD).some(written))) score += 1;
    return score;
  };
  // Erratas: solo si la búsqueda exacta no encuentra nada, una palabra vale con 1 cambio (2 desde 7 letras).
  const nearWord = (a, b, max) => {
    if (Math.abs(a.length - b.length) > max) return false;
    let prev = Array.from({length: b.length + 1}, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i]; let low = i;
      for (let j = 1; j <= b.length; j++) { cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); if (cur[j] < low) low = cur[j]; }
      if (low > max) return false;
      prev = cur;
    }
    return prev[b.length] <= max;
  };
  const fuzzyMax = term => term.length >= 7 ? 2 : term.length >= 4 ? 1 : 0;
  // Primero, palabras enteras parecidas («hobit» → «hobbit»); el principio parecido («habitamos») solo si no hay ninguna (24/12).
  let fuzzyStart = false;
  let nearSeen = new Map(), nearFor = '';
  const nearTerm = (term, w, max) => {
    const key = term + fuzzyStart; if (key !== nearFor) { nearFor = key; nearSeen = new Map(); }
    let near = nearSeen.get(w);
    if (near === undefined) nearSeen.set(w, near = nearWord(term, w, max) || (fuzzyStart && w.length > term.length && nearWord(term, w.slice(0, term.length), max)));
    return near;
  };
  const fuzzyTerm = (card, term) => { const max = fuzzyMax(term), rows = max && !card.dataset.search ? rowsNear(term, max) : null; return Boolean(max) && (!rows || rows[card.order] === 1) && fieldWords(card).some(words => words.some(w => nearTerm(term, w, max))); };
  let fuzzyQuery = null, cardsEpoch = 0, searchWarm = null, searchWarmed = false;
  // <pajar-busqueda> La primera búsqueda normalizaba dos veces el texto de los 44.000 libros, uno a uno (30/12: ~3 s con CPU 4x).
  // Ahora los textos van tal cual en una sola cadena y lo que se adapta es lo escrito: cada letra se busca con todas sus
  // formas (a, A, á, Å…) y entre letra y letra caben los signos y espacios que «compact» quita. Mismos libros en una pasada.
  const LINE = '\u0001';
  let hay = '', hayStarts = null, hayRows = new Map(), letterForms = null;
  const setHaystack = texts => {
    hayRows = new Map(); hay = ''; hayStarts = null;
    if (!texts) return;
    hay = texts.join(LINE) + LINE; hayStarts = new Uint32Array(texts.length + 1);
    texts.forEach((text, i) => { hayStarts[i + 1] = hayStarts[i] + text.length + 1; });
  };
  const formsOf = () => {
    if (letterForms) return letterForms;
    letterForms = new Map();
    for (const [from, to] of [[0x30, 0x7a], [0xaa, 0x24f], [0x1e00, 0x1eff], [0x212a, 0x212b], [0x2c60, 0x2c7f], [0xa720, 0xa7ff]]) for (let i = from; i <= to; i++) {
      const ch = String.fromCharCode(i), folded = normalize(ch);
      if (folded.length === 1 && /[\p{L}\p{N}]/u.test(folded)) letterForms.set(folded, (letterForms.get(folded) || (ch === folded ? '' : folded)) + ch);
    }
    return letterForms;
  };
  const WORD = '[\\p{L}\\p{N}]', GAP = '[^\\p{L}\\p{N}' + LINE + ']*', MARKS = '\\p{M}*';
  const letters = (word, between) => { const forms = [...word].map(ch => formsOf().get(ch)); return forms.length && !forms.includes(undefined) ? forms.map(f => '[' + f + ']').join(between) : null; };
  // Qué libros (por su orden en la lista) cumplen un patrón, en una pasada: visto uno, se salta al siguiente.
  const scan = (key, pattern) => {
    let rows = hayRows.get(key);
    if (rows !== undefined) return rows;
    const source = pattern(); rows = null;
    if (source) {
      if (!hayStarts) setHaystack(cards.map(sourceOf));
      const total = hayStarts.length - 1, wanted = new RegExp(source, 'gu');
      rows = new Uint8Array(total);
      for (let row = 0, hit; row < total && (hit = wanted.exec(hay)); wanted.lastIndex = hayStarts[++row]) {
        let end = total;
        while (row + 1 < end) { const mid = (row + end) >> 1; if (hayStarts[mid] <= hit.index) row = mid; else end = mid; }
        rows[row] = 1;
      }
    }
    if (hayRows.size >= 40) hayRows.delete(hayRows.keys().next().value);
    hayRows.set(key, rows);
    return rows;
  };
  // Los que llevan el término; null si trae letras de otro alfabeto y hay que mirarlos uno a uno.
  const rowsWith = flat => scan(flat, () => letters(flat, GAP));
  // Los que PUEDEN tener una palabra a `max` cambios: partido el término en max+1 trozos, al menos uno queda intacto y casi en
  // su sitio. Solo a esos se les miran las palabras (antes, a los 44.000: ~9 s de bloqueo con CPU 4x por una errata).
  const rowsNear = (term, max) => scan('~' + max + term, () => {
    const size = term.length / (max + 1), parts = [];
    for (let i = 0; i <= max; i++) {
      const from = Math.round(i * size), part = letters(term.slice(from, Math.round((i + 1) * size)), MARKS);
      if (!part) return null;
      parts.push(`${part}(?<=(?<!${WORD}${MARKS})(?:${WORD}${MARKS}){${Math.max(0, from - max)},${from + max}}${part})`);
    }
    return parts.join('|');
  });
  // </pajar-busqueda>
  const indexCards = list => {
    cards = list; cardsEpoch++; setHaystack(null);
    cards.forEach((card, i) => { card.order = i; });
    // Antes de bajar el índice solo están las tarjetas de esta página: lo que hay en todo el catálogo lo dice el HTML.
    hasDiscounts = 'catalogueDiscounts' in root.dataset || cards.some(card => card.dataset.formatDiscounts);
    searchWarm = null; searchWarmed = false;
  };
  // Texto de búsqueda reunido a trozos antes de la primera búsqueda escrita (24/12)
  const warmSearch = () => searchWarm || (searchWarm = (async (epoch, list) => {
    // El resto del índice llega antes que los textos y hace falta para las tarjetas: se une en esa espera, no después.
    if (textsMissing) addRest().catch(() => {});
    try { await addTexts(); } catch {
      searchWarm = null;
      const count = countLine(); if (count && !syncing) count.textContent = 'No se pudo cargar el buscador. Vuelve a intentarlo.';
      return false;
    }
    const texts = [];
    if (await inSlices(list, card => texts.push(sourceOf(card)), () => epoch !== cardsEpoch) && epoch === cardsEpoch) { setHaystack(texts); searchWarmed = true; }
  })(cardsEpoch, cards));
  indexCards([...root.querySelectorAll('[data-catalogue-book]')].map(cardFromElement));
  const fields = form ? [...form.elements].filter(f => f.dataset.filter) : [];
  const sortField = fields.find(f => f.dataset.filter === 'orden');
  // Resalta lo buscado en título, autor y editorial como un Ctrl+F (<mark> ya trae el amarillo del navegador).
  const HIT_SELECTOR = 'h3, .catalogue-author, .catalogue-byline';
  const foldChar = ch => { const n = normalize(ch); return n.length === 1 ? n : ch.toLocaleLowerCase('es'); };
  // Con erratas («alanna» → «19 libros parecidos») se marca la palabra parecida que trajo el libro (20/12).
  const markHits = (els, terms, fuzzy = false) => {
    const words = [...new Set(terms.map(([term]) => term).filter(t => t.length >= 2))];
    const near = fuzzy ? words.map(w => [w, fuzzyMax(w)]).filter(([, max]) => max) : [];
    for (const el of els) {
      for (const old of el.querySelectorAll('mark.catalogue-hit')) old.replaceWith(old.textContent);
      if (!words.length) continue;
      for (const target of el.querySelectorAll(HIT_SELECTOR)) {
        target.normalize();
        const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT), nodes = [];
        while (walker.nextNode()) nodes.push(walker.currentNode);
        for (const node of nodes) {
          const text = node.nodeValue, flat = [...text].map(foldChar).join('');
          if (flat.length !== text.length) continue;
          const ranges = [];
          for (const w of words) for (let at = flat.indexOf(w); at >= 0; at = flat.indexOf(w, at + w.length)) ranges.push([at, at + w.length]);
          if (near.length) for (const m of flat.matchAll(/[\p{L}\p{N}]+/gu)) if (near.some(([w, max]) => nearTerm(w, m[0], max))) ranges.push([m.index, m.index + m[0].length]);
          if (!ranges.length) continue;
          ranges.sort((a, b) => a[0] - b[0]);
          const out = document.createDocumentFragment(); let pos = 0;
          for (const [start, end] of ranges) {
            if (start < pos) continue;
            if (start > pos) out.append(text.slice(pos, start));
            const mark = document.createElement('mark'); mark.className = 'catalogue-hit'; mark.textContent = text.slice(start, end); out.append(mark);
            pos = end;
          }
          if (pos < text.length) out.append(text.slice(pos));
          node.replaceWith(out);
        }
      }
    }
  };

  // Categorías de Amazon (David, 22/12): «Tipo de libro» > «Género» > «Subgénero», dependientes entre sí, y la fila de grupos grandes
  const ceder = () => new Promise(resolve => setTimeout(resolve, 0));
  await ceder();
  const ROUTE_KEYS = catalogueRules.ROUTE_KEYS;
  const routeData = (() => { try { const el = form?.querySelector('script[data-catalogue-routes]'); const d = el ? JSON.parse(el.textContent) : null; return d && d.names && Array.isArray(d.routes) ? d : null; } catch { return null; } })();
  const routeTable = catalogueRules.routeTable(routeData);
  const ROUTE_NAMES = Object.fromEntries(ROUTE_KEYS.map(k => [k, new Map((routeData?.names?.[k] || []).map(x => [x[0], x[1]]))]));
  // De quién cuelga cada opción: «Romántica» es de Cómic y manga, no de Novela; fuera de su tipo no se entendía (24/12).
  const PARENT_OF = {tipo: 'grande', gen: 'tipo', sub: 'gen'}, routeParents = {};
  const parentsOf = k => !PARENT_OF[k] ? null : routeParents[k] || (routeParents[k] = (() => {
    const of = new Map(), up = PARENT_OF[k];
    for (const r of routeTable) for (const x of r[k]) { if (!of.has(x)) of.set(x, new Set()); r[up].forEach(y => of.get(x).add(y)); }
    const order = [...ROUTE_NAMES[up].keys()];
    return new Map([...of].map(([x, ys]) => [x, order.filter(y => ys.has(y))]));
  })());
  const adoptRoutes = next => {
    routeData.names = next.names; routeData.routes = next.routes; routeData.orden = next.orden;
    routeTable.length = 0; for (const r of catalogueRules.routeTable(next)) routeTable.push(r);
    for (const k of ROUTE_KEYS) { delete routeParents[k]; for (const [value, name] of next.names[k] || []) ROUTE_NAMES[k].set(value, name); }
    indexRoutes();
  };
  // Tipo, Género y Subgénero no se crean al cargar (26/12)
  const routeLists = new Map(routeData && form ? ROUTE_KEYS.map(k => [k, form.querySelector('[data-facet-group="' + k + '"] .catalogue-facet__options')])
    .filter(([k, list]) => list && !list.children.length && Array.isArray(routeData.names[k]) && routeData.names[k].some(([value, name]) => typeof value === 'string' && typeof name === 'string')) : []);
  const mountRoute = k => {
    const list = routeLists.get(k);
    if (!list) return;
    routeLists.delete(k);
    const frag = document.createDocumentFragment(), sections = new Map(), routeParents = parentsOf(k);
    for (const [value, name, count] of Array.isArray(routeData.names[k]) ? routeData.names[k] : []) {
      if (typeof value !== 'string' || typeof name !== 'string') continue;
      const label = document.createElement('label'), input = document.createElement('input'), span = document.createElement('span'), small = document.createElement('small');
      label.className = 'catalogue-check';
      input.type = 'checkbox'; input.id = 'casilla-' + k + '=' + value; input.name = k; input.value = value; input.dataset.facet = k;
      span.textContent = name; small.dataset.facetCount = ''; small.textContent = '(' + fmt(Number(count) || 0) + ')';
      // Sin libros, oculta desde la primera pintura, como la deja renderFacets: si no, aparecía y desaparecía al cargar.
      if (!(Number(count) > 0)) { label.hidden = true; input.disabled = true; }
      label.append(input, span, small);
      const parents = routeParents?.get(value) || [];
      // «Género», con subtítulo por tipo de libro (David, 21/12). El que está en dos tipos (Terror: novela y cómic) va bajo
      // los dos nombres juntos: su casilla trae libros de ambos.
      if (k === 'tipo' && parents.length) { const id = parents.join(' '); label.dataset.section = id; if (!sections.has(id)) sections.set(id, {parents, labels: []}); sections.get(id).labels.push(label); continue; }
      // «Subgénero» y «Sub-subgénero»: de qué género cuelga, en gris (solo se ve sin nada elegido por encima: data-facet-context).
      if (parents.length && parents.length < 3) span.dataset.context = parents.map(y => ROUTE_NAMES[PARENT_OF[k]].get(y)).join(' / ');
      frag.append(label);
    }
    const rank = [...ROUTE_NAMES.grande.keys()], at = (section, i) => section.parents[i] ? rank.indexOf(section.parents[i]) : -1;
    for (const [id, section] of [...sections].sort(([, a], [, b]) => at(a, 0) - at(b, 0) || at(a, 1) - at(b, 1))) {
      const head = document.createElement('p'); head.className = 'catalogue-facet__section'; head.dataset.sectionHead = id;
      head.textContent = section.parents.map(y => ROUTE_NAMES.grande.get(y)).join(' · ');
      head.hidden = section.labels.every(label => label.hidden);
      frag.append(head, ...section.labels);
    }
    list.append(frag);
    collectBoxes();
  };
  // Las casillas no cambian tras crearse: por faceta y con su <label>, para no recorrer las 1.500 en cada pintura. Al
  // crear un grupo se vuelven a leer en el orden de la página, el de siempre (el de las etiquetas de filtros activos).
  const boxes = [], boxesByFacet = new Map();
  const collectBoxes = () => {
    boxes.splice(0, boxes.length, ...(form ? form.querySelectorAll('input[data-facet]') : []));
    boxesByFacet.clear();
    for (const b of boxes) { const k = b.dataset.facet; if (!boxesByFacet.has(k)) boxesByFacet.set(k, []); boxesByFacet.get(k).push(b); }
  };
  // Las facetas, en el orden de la página contando las que aún no tienen casillas (el del hash de los enlaces).
  const pageFacets = new Set(form ? [...form.querySelectorAll('input[data-facet], [data-facet-group]')].flatMap(el => el.dataset.facet ? [el.dataset.facet] : routeLists.has(el.dataset.facetGroup) ? [el.dataset.facetGroup] : []) : []);
  mountRoute('grande');
  if (!boxes.length) collectBoxes();
  // El resto, un grupo por tarea (el de 1.100 subgéneros son ~0,15 s con CPU 4x); `now`, todos ya.
  let routesMounted = null;
  const mountRoutes = (now = false) => routesMounted || (routesMounted = (async () => { for (const k of [...routeLists.keys()]) { if (!now) await ceder(); mountRoute(k); } })());
  // Abrir Tipo, Género o Subgénero antes de que estén creadas (clic o teclado en su cabecera): se crean en ese mismo toque.
  form?.addEventListener('click', event => { const group = event.target.closest?.('summary')?.parentElement; if (group && routeLists.has(group.dataset.facetGroup)) mountRoute(group.dataset.facetGroup); }, true);
  // Una sección baja del panel se despliega bajo el borde: al abrirla a mano se sube lo justo para que se vea lo que trae.
  form?.addEventListener('click', event => { const group = event.target.closest?.('summary')?.closest('details.catalogue-facet'); if (group) { delete group.dataset.sola; setTimeout(() => { if (group.open) group.scrollIntoView({block: 'nearest', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth'}); }, 50); } });
  await ceder();
  const boxesOf = k => boxesByFacet.get(k) || [];
  const labelOfBox = new WeakMap(), labelOf = box => { let label = labelOfBox.get(box); if (label === undefined) labelOfBox.set(box, label = box.closest('label')); return label; };
  const KNOWN_FACETS = ['grupo', 'genero', 'edad', 'formato'];
  const FACETS = [...KNOWN_FACETS.filter(k => pageFacets.has(k) || !pageFacets.size), ...[...pageFacets].filter(k => !KNOWN_FACETS.includes(k))];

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
  // Los de Amazon, en orden alfabético (los grandes, en su orden fijo): el del JSON.
  const FIXED_ORDER = ['grupo', 'edad', 'formato', 'idioma', 'premio', 'plazo', ...ROUTE_KEYS];
  const ROUTE_FACETS = ROUTE_KEYS.filter(k => FACETS.includes(k));
  const pick = x => Array.isArray(x) ? x : x ? [x] : [];
  let market = { offers: [], ratings: [], sales_ranks: [] };
  let currentPage = 1;
  let pushNext = false, editing = null;
  // El mismo tamaño que pinta el servidor: con 24 fijo, al hidratar la página se recortaba (48 a 24) mientras se bajaba.
  const pageSize = Number(root.dataset.cataloguePageSize) || Math.max(24, cards.length);
  let offersIndex = new Map(), ratingsIndex = new Map(), ranksIndex = new Map();
  // Cada fecha distinta se lee una vez (30/12): 38.000 entradas comparten unas 60, y se releían todas en cada refresco.
  const stamp = (seen => s => { let n = seen.get(s); if (n === undefined) seen.set(s, n = typeof s === 'string' && /T.*(?:Z|[+-]\d\d:\d\d)$/.test(s) ? Date.parse(s) : NaN); return n; })(new Map());
  const fresh = (e, hours) => { const start = stamp(e.actualizado_en), end = stamp(e.caduca_en), now = Date.now(); return Number.isFinite(start) && Number.isFinite(end) && start <= now && end > now && end > start && end - start <= hours * 3600000 && now - start <= hours * 3600000; };
  const safeURL = (raw, hosts, path) => { try { const u = new URL(raw); return u.protocol === 'https:' && !u.username && !u.password && !u.port && hosts.includes(u.hostname) && path.test(u.pathname) ? u : null; } catch { return null; } };
  // Lo fijo de una oferta o una valoración (enlace, moneda, formato, números) se mira una vez por objeto
  const shapeOk = new WeakMap(), once = (x, test) => { let ok = shapeOk.get(x); if (ok === undefined) shapeOk.set(x, ok = test(x)); return ok; };
  const offerShape = o => { const u = safeURL(o.url, ['amazon.es', 'www.amazon.es'], /\/(?:dp|gp\/product)\/[A-Z0-9]{10}(?:\/|$)/); return Boolean(o.moneda === 'EUR' && o.tipo === 'compra' && ['tapa-blanda', 'tapa-dura', 'bolsillo', 'ebook', 'audiolibro'].includes(o.formato) && Number.isSafeInteger(o.precio_centimos) && o.precio_centimos > 0 && o.precio_centimos < 100000000 && u && /^[A-Za-z0-9-]+$/.test(u.searchParams.get('tag') || '')); };
  const validOffer = o => fresh(o, 24) && once(o, offerShape);

  const validRank = r => fresh(r, 216) && r.fuente === 'amazon_es_books' && Number.isSafeInteger(r.posicion) && r.posicion > 0 && r.posicion < 1e8;
  const rankFor = id => ranksIndex.get(id)?.posicion ?? null;
  const ratingSource = r => ['google_books', 'hardcover', 'amazon'].includes(r.fuente) ? r.fuente : !r.fuente || r.fuente === 'goodreads' ? 'goodreads' : null;
  const validRating = r => fresh(r, 720) && once(r, ratingShape);
  const ratingShape = r => {
    if (!Number.isFinite(r.puntuacion) || r.puntuacion < 1 || r.puntuacion > 5 || !Number.isSafeInteger(r.numero_valoraciones) || r.numero_valoraciones < (r.fuente === 'amazon' ? 1 : 5)) return false;
    const source = ratingSource(r);
    if (source === 'goodreads') return Boolean(safeURL(r.url, ['www.goodreads.com', 'goodreads.com'], /^\/book\/show\/\d/));
    if (source === 'google_books') { const link = safeURL(r.url, ['books.google.com'], /^\/books$/); return Boolean(link && /^[A-Za-z0-9_-]{1,150}$/.test(link.searchParams.get('id') || '')); }
    if (source === 'hardcover') return Boolean(safeURL(r.url, ['hardcover.app', 'www.hardcover.app'], /^\/books\/[a-z0-9]+(?:-[a-z0-9]+)*$/));
    // El enlace de siempre se reconoce sin montar un URL: eran 31.000 en cada carga (30/12).
    if (source === 'amazon') return /^https:\/\/www\.amazon\.es\/dp\/[A-Z0-9]{10}(?:[?#]|$)/.test(r.url) || Boolean(safeURL(r.url, ['www.amazon.es', 'amazon.es'], /^\/dp\/[A-Z0-9]{10}$/));
    return false;
  };

  const discount = o => Number.isSafeInteger(o.precio_referencia_centimos) && o.precio_referencia_centimos > o.precio_centimos ? Math.round((o.precio_referencia_centimos - o.precio_centimos) / o.precio_referencia_centimos * 100) : 0;

  const offersFor = id => (offersIndex.get(id) || []).filter(o => fresh(o, 24));
  // «Mejor valorados» junta nota y cantidad de votos (David, 24/12): un 5,0 con 30 votos no gana a un 4,8 con 4.000.
  // Media ponderada: cada libro parte de 500 votos de 4 estrellas y los suyos mandan más cuantos más tiene.
  const amazonRating = id => ratingsIndex.get(id)?.find(r => r.fuente === 'amazon' && fresh(r, 720));
  const weighted = r => (r.puntuacion * r.numero_valoraciones + 4 * 500) / (r.numero_valoraciones + 500);
  const byRating = (a, b) => {
    const x = amazonRating(a), y = amazonRating(b);
    if (!x || !y) return x ? -1 : y ? 1 : 0;
    return weighted(y) - weighted(x) || y.numero_valoraciones - x.numero_valoraciones;
  };
  const ratingFor = id => (ratingsIndex.get(id) || []).find(r => fresh(r, 720));
  const madridDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' });
  let dateMinute = -1, dateValue;
  const today = () => {
    const minute = Math.floor(Date.now() / 60000);
    if (minute !== dateMinute) { dateMinute = minute; dateValue = madridDate.format(new Date()); }
    return dateValue;
  };
  const ageDays = s => catalogueRules.ageDays(s, today());
  const daysAgo = n => new Date(Date.parse(today() + 'T00:00:00Z') - n * 86400000).toISOString().slice(0, 10);
  const isNew = (s, window) => { const days = ageDays(s); return window === 'proximamente' ? days < 0 : days >= 0 && (window === '15' ? days < 15 : days <= Number(window)); };
  function renderNovelty(scope = root) {
    for (const label of scope.querySelectorAll('[data-release-label]')) {
      const fresh = isNew(label.dataset.releaseLabel, '30'),
      upcoming = !fresh && isNew(label.dataset.releaseLabel, 'proximamente');
      const text = fresh ? 'Novedad' : upcoming ? 'Pr\u00f3ximamente' : '';
      const estado = fresh ? 'novedad' : upcoming ? 'proximo' : '';
      if (label.dataset.estado !== estado) label.dataset.estado = estado;
      if (label.dataset.releaseFallback !== undefined) {
        const shown = text || label.dataset.releaseFallback;
        if (label.textContent !== shown) label.textContent = shown;
        label.classList.toggle('catalogue-novelty', fresh || upcoming);
      } else { if (label.textContent !== text) label.textContent = text; if (label.hidden !== !text) label.hidden = !text; }
    }    syncCoverNames(scope);
  }

  // WCAG 2.5.3: la portada es un enlace cuyo texto visible son sus insignias («Más vendido», «Novedad»); el nombre accesible las lleva delante.
  function syncCoverNames(scope) {
    for (const link of scope.querySelectorAll('.catalogue-card__cover')) {
      if (link.dataset.nameBase === undefined) link.dataset.nameBase = link.getAttribute('aria-label') || '';
      const base = link.dataset.nameBase;
      if (!base) continue;
      const shown = [...link.querySelectorAll('.catalogue-badge, .catalogue-novelty')].filter(n => !n.hidden && n.textContent.trim()).map(n => n.textContent.trim());
      const name = shown.length ? shown.join(' ') + ': ' + base : base;
      if (link.getAttribute('aria-label') !== name) link.setAttribute('aria-label', name);
    }
  }

  function stateHash(v) {
    const hash = new URLSearchParams(Object.entries(v).filter(([k, value]) => !FACETS.includes(k) && value && !(k === 'orden' && value === 'editorial')));
    for (const k of FACETS) for (const x of v[k]) hash.append(k, x);
    return hash;
  }
  // Un número fuera de los límites absolutos (0–100000 €) no es un filtro; el min/max dinámico del campo es el de los resultados y no lo invalida («Hasta 5 €» con todo a más de 37 € da 0 libros).
  const NUMBER_LIMITS = [0, 1e5];
  const outOfRange = f => f.type === 'number' && f.value !== '' && !(f.value >= NUMBER_LIMITS[0] && f.value <= NUMBER_LIMITS[1]);
  const fieldValue = f => f.type === 'checkbox' ? (f.checked ? f.value : '') : outOfRange(f) ? '' : f.value.trim();
  // La dirección guarda la búsqueda sin espacios sueltos: reponerla mientras se escribe se comería el espacio recién puesto.
  const setField = (f, value) => { if (value && f === document.activeElement && f.type === 'search' && f.value.trim() === value) return; if (f.type === 'checkbox') { f.checked = !!value; f.value = value || '1'; } else { f.value = value; if (outOfRange(f)) f.value = ''; } };
  const values = () => ({...Object.fromEntries(fields.map(f => [f.dataset.filter, f.disabled ? '' : fieldValue(f)])), ...Object.fromEntries(FACETS.map(k => [k, boxesOf(k).filter(b => b.checked).map(b => b.value)]))});
  // Vistas Kindle y Audiolibros (20/12, David): pulsar «Kindle» arriba es exactamente marcar solo Kindle en el panel.
  // El modo es «un solo formato marcado que tiene vista propia»: URL, título, h1, cabecera y enlaces pasan a los de esa vista.
  const formatRoutes = (() => {
    try {
      const raw = JSON.parse(root.dataset.catalogueFormatRoutes || '{}'), out = {};
      for (const k of Object.keys(raw).filter(k => MODE_KEYS.includes(k))) { const r = raw[k]; if (r && /^\/[a-z0-9/-]*\/$/.test(r.url || '') && typeof r.title === 'string' && typeof r.h1 === 'string' && (!k || typeof r.boton === 'string')) out[k] = r; }
      return out[''] ? out : {};
    } catch { return {}; }
  })();
  // Películas y Música (28/12) son lo mismo con otra casilla: su clave es «faceta:valor». Con un formato o un precio pedidos
  // no hay vista: es un filtro más sobre el catálogo.
  const modeParts = mode => mode.includes(':') ? mode.split(':') : ['formato', mode];
  const isMode = (box, mode) => { const [k, value] = modeParts(mode); return Boolean(mode) && box.dataset.facet === k && box.value === value; };
  const formatMode = v => {
    const f = v.formato || [], p = v.pantalla || [];
    if (f.length) return f.length === 1 && f[0] && formatRoutes[f[0]] ? f[0] : '';
    if (p.length !== 1 || !formatRoutes['pantalla:' + p[0]] || /^precio_/.test(v.orden || '')) return '';
    return Object.keys(v).some(k => /^precio_/.test(k) && v[k]) ? '' : 'pantalla:' + p[0];
  };
  // El estado que deja pulsar un botón: las vistas se excluyen entre sí y los demás filtros se conservan.
  const nextView = (v, f, on) => {
    const [k, value] = modeParts(f), next = {...v, formato: [], pantalla: (v.pantalla || []).filter(p => !formatRoutes['pantalla:' + p])};
    if (on) return next;
    next[k] = [value]; next.precio_formato = '';
    if (k === 'pantalla') for (const key of Object.keys(next)) if (/^precio_/.test(key)) next[key] = '';
    if (/^precio_/.test(next.orden || '') && next.orden !== 'precio_' + f) next.orden = 'editorial';
    return next;
  };
  const modeOfPath = path => Object.keys(formatRoutes).find(k => k && formatRoutes[k].url === path) || '';
  const routeFor = mode => mode ? formatRoutes[mode].url : modeOfPath(location.pathname) ? formatRoutes[''].url : location.pathname;
  const routeOf = v => routeFor(formatMode(v));
  const hashOf = v => { const mode = formatMode(v); return stateHash(mode ? {...v, [modeParts(mode)[0]]: []} : v); };
  const priceField = () => fields.find(f => f.dataset.filter === 'precio_formato');
  // El orden por precio de otro formato no tiene sentido dentro de una vista: vuelve al de por defecto.
  const fitMode = () => {
    const mode = formatMode(values());
    if (!mode) return;
    if (sortField && /^precio_/.test(sortField.value) && sortField.value !== 'precio_' + mode) sortField.value = 'editorial';
    const pf = priceField(); if (pf && pf.value && pf.value !== mode) pf.value = '';
  };
  const syncMode = v => {
    if (!formatRoutes['']) return;
    const mode = formatMode(v);
    for (const a of root.querySelectorAll('[data-format-view]')) {
      const f = a.dataset.formatView, on = f === mode;
      if (!formatRoutes[f]) continue;
      if (a.getAttribute('aria-pressed') !== String(on)) a.setAttribute('aria-pressed', String(on));
      // Pulsado: sale al catálogo con los demás filtros. Sin pulsar: entra en su vista con los demás filtros.
      const next = nextView(v, f, on), key = formatMode(next), hash = hashOf(next);
      const href = (key ? formatRoutes[key].url : formatRoutes[''].url) + (hash.size ? '#' + hash : '');
      if (a.getAttribute('href') !== href) a.setAttribute('href', href);
    }
    const route = formatRoutes[mode] || formatRoutes[''];
    if (document.title !== route.title) document.title = route.title;
    const h1 = document.querySelector('.catalogue-heading h1'); if (h1 && h1.textContent !== route.h1) h1.textContent = route.h1;
    const canonical = document.querySelector('link[rel=canonical]'); if (canonical) { const href = new URL(route.url, canonical.href).href; if (canonical.href !== href) canonical.href = href; }
    if (mode) { if (root.dataset.formatMode !== mode) root.dataset.formatMode = mode; } else delete root.dataset.formatMode;
    for (const intro of root.querySelectorAll('[data-format-intro]')) { const hide = intro.dataset.formatIntro !== mode; if (intro.hidden !== hide) intro.hidden = hide; }
    // Un aviso como mucho: el del formato manda y, si no, el de la primera casilla marcada que tenga uno (extras_amazon.AVISOS).
    let shown = Boolean(mode);
    for (const intro of root.querySelectorAll('[data-filter-intro]')) {
      const [k, value] = intro.dataset.filterIntro.split('='), on = !shown && [].concat(v[k] || []).includes(value);
      shown ||= on; if (intro.hidden === on) intro.hidden = !on;
    }
    // Dentro de la vista solo se ofrece el precio y el orden por precio de su formato.
    const pf = priceField();
    for (const o of [...(sortField?.options || [])].filter(o => /^precio_/.test(o.value)).concat([...(pf?.options || [])].filter(o => o.value))) {
      const value = o.value.replace(/^precio_/, ''), off = Boolean(mode) && value !== mode;
      if (o.hidden !== off) { o.hidden = off; o.disabled = off; }
    }
  };
  // En la vista, la tarjeta lleva a la compra de ese formato: portada, título y botón; el audiolibro, a la compra (la prueba
  // de Audible va una vez, arriba); «Ver ficha», a los formatos de la ficha. Al salir de la vista se restaura.
  // En Películas y Música, botón y título llevan a la película, la serie o el disco (data-ver-href), y una línea dice cuál es:
  // la portada es la del libro.
  // El texto del botón de cada vista viene del servidor (formatRoutes[…].boton): lo usa también la página ya montada.
  const modeSaved = new WeakMap();
  const buyText = (cta, text) => { const arrow = document.createElement('span'); arrow.setAttribute('aria-hidden', 'true'); arrow.textContent = '\u2197'; cta.replaceChildren(text + ' ', arrow); };
  // La página de una vista sale con sus tarjetas ya apuntando a lo suyo; lo general va en data-base-*. Se repone antes de aplicar
  // la vista que toque, para que al quitarla quede el botón de siempre.
  const baseCard = el => {
    for (const node of el.querySelectorAll('[data-base-href]')) {
      const {baseHref, baseLabel, baseText} = node.dataset;
      node.setAttribute('href', baseHref);
      if (baseLabel) node.setAttribute('aria-label', baseLabel);
      if (baseText) { buyText(node, baseText); delete node.dataset.gc; }
      for (const k of ['baseHref', 'baseLabel', 'baseText']) delete node.dataset[k];
    }
  };
  // Segunda fila de la vista: lo que cuesta con la suscripción, con el enlace propio de su prueba.
  const memberRow = (cell, mode) => {
    const li = cell.closest('li').cloneNode(true), a = li.querySelector('a'), socio = cell.dataset.socio, name = li.querySelector('span'), strong = li.querySelector('strong'), sr = li.querySelector('.sr-only');
    delete a.dataset.purchaseFormat;
    if (name) name.textContent = mode === 'ebook' ? 'Kindle+' : 'Con Audible';
    if (strong) strong.textContent = socio && socio !== 'Incluido' ? socio : socio ? 'Gratis con la prueba' : 'Prueba gratis';
    if (sr) sr.textContent = ' (suscripción de Amazon que se renueva de pago; otra pestaña)';
    return li;
  };
  const modeCards = (els, mode) => {
    const pantalla = mode.includes(':');
    for (const el of els) {
      let saved = modeSaved.get(el);
      if (!saved) baseCard(el);
      if ((saved?.mode ?? '') === mode) continue;
      if (saved) {
        for (const node of saved.extra) node.remove();
        for (const li of saved.shown) li.hidden = true;
        for (const [node, s] of saved.nodes) {
          node.setAttribute('href', s.href);
          if (s.label == null) node.removeAttribute('aria-label'); else node.setAttribute('aria-label', s.label);
          if (s.html != null) { node.className = s.cls; node.innerHTML = s.html; if (s.gc == null) delete node.dataset.gc; else node.dataset.gc = s.gc; }
        }
      }
      saved = {mode, nodes: new Map(), extra: [], shown: []}; modeSaved.set(el, saved);
      if (!mode) continue;
      const keep = (node, html = false) => { if (!saved.nodes.has(node)) saved.nodes.set(node, {href: node.getAttribute('href'), label: node.getAttribute('aria-label'), cls: node.className, html: html ? node.innerHTML : null, gc: node.dataset.gc ?? null}); return node; };
      const ficha = el.querySelector('.catalogue-card__ficha');
      if (ficha?.getAttribute('href')) keep(ficha).setAttribute('href', ficha.getAttribute('href').split('#')[0] + (pantalla ? '#en-la-pantalla' : '#formatos'));
      // Portada de ese formato (David, 21/12): solo cambia la imagen; sin la suya, se queda la general.
      const own = pantalla ? null : el.querySelector('.catalogue-card__cover img[data-cover-' + mode + ']');
      if (own) {
        keep(own.closest('.catalogue-card__cover'), true);
        const at = n => own.getAttribute('data-cover-' + mode + n), [w, h] = (at('-size') || '').split(' ');
        if (at('-srcset')) own.setAttribute('srcset', at('-srcset')); else own.removeAttribute('srcset');
        own.setAttribute('src', at(''));
        if (w && h) { own.setAttribute('width', w); own.setAttribute('height', h); }
      }
      const cell = el.querySelector(pantalla ? '.catalogue-formats--card [data-cell-view="' + mode + '"] a' : '.catalogue-formats--card [data-purchase-format="' + mode + '"]');
      // Una película que no está en Prime Video enseña su fila, pero portada, título y botón siguen vendiendo el libro.
      const buy = cell && (cell.dataset.verHref || (!pantalla && (cell.dataset.buyHref || cell.getAttribute('href'))));
      if (!cell || (!buy && !pantalla)) continue;
      if (buy) for (const node of el.querySelectorAll('.catalogue-card__cover, h3 a')) if (/\bsponsored\b/.test(node.rel)) keep(node).setAttribute('href', buy);
      const cta = buy && el.querySelector('.catalogue-card__buy');
      if (cta) {
        const label = cta.getAttribute('aria-label') || '', obra = cell.dataset.obra, boton = formatRoutes[mode].boton;
        keep(cta, true).setAttribute('href', buy);
        buyText(cta, boton);
        if (obra) { cta.setAttribute('aria-label', boton + ': ' + obra + ' (otra pestaña)'); cta.dataset.gc = 'pantalla-ver-vista'; }
        else if (label.includes(':')) cta.setAttribute('aria-label', boton + label.slice(label.indexOf(':')));
      }
      if (pantalla) {
        const li = cell.closest('li');
        if (li.hidden) { li.hidden = false; saved.shown.push(li); }
        const strong = cell.querySelector('strong'), obra = document.createElement('li');
        if (strong && strong.textContent === 'Prime Video') { keep(cell, true); strong.textContent = 'Alquilar o comprar'; }
        // «Gratis con Prime» junto a «Ver en Prime Video» no decía que lleva a otra cosa: a la prueba de Prime.
        if (strong && strong.textContent === 'Gratis con Prime') { keep(cell, true); cell.querySelector('span').textContent = 'Con Prime'; strong.textContent = 'Gratis con la prueba'; }
        obra.className = 'catalogue-format__obra'; obra.dataset.cellView = mode; obra.textContent = cell.dataset.obra || '';
        li.before(obra); saved.extra.push(obra);
        continue;
      }
      if (cell.dataset.buyHref) {
        const member = memberRow(cell, mode), papel = Number(cell.dataset.buyPapel) || 0;
        keep(cell, true).setAttribute('href', cell.dataset.buyHref);
        cell.classList.remove('is-trial'); cell.dataset.gc = (mode === 'ebook' ? 'kindle' : mode) + '-compra-vista';
        const name = cell.querySelector('span'); if (name) name.textContent = mode === 'ebook' ? 'Kindle' : cell.dataset.socio ? 'Sin Audible' : 'Audiolibro';
        const strong = cell.querySelector('strong'); if (strong && cell.dataset.buyPrice) strong.textContent = cell.dataset.buyPrice;
        if (strong && papel) { const em = document.createElement('em'); em.className = 'catalogue-format__papel'; if (cell.dataset.offerChecked) em.dataset.offerChecked = cell.dataset.offerChecked; em.textContent = '-' + papel + ' % que en papel'; strong.append(' ', em); readingOffers.prune(cell); }
        const sr = cell.querySelector('.sr-only'); if (sr) sr.textContent = cell.dataset.buyPrice ? ': ' + cell.dataset.buyPrice + ' en Amazon (otra pestaña)' : ' en Amazon (otra pestaña)';
        cell.closest('li').after(member); saved.extra.push(member);
      }
    }
  };
  // La etiqueta de la tarjeta es la categoría principal del libro; con un filtro puesto, la que ha hecho que salga. Si no, 1 de
  // cada 4 tarjetas decía otra cosa (Terror marcado y «Misterio y thriller» en más de la mitad, 24/12). Al quitarlo vuelve la suya.
  const tagsSaved = new WeakMap(), TAG_CHARS = 34;
  const routeTags = (list, v) => {
    if (!routeData) return;
    const key = JSON.stringify(ROUTE_KEYS.map(k => pick(v[k]))), filtered = ROUTE_KEYS.some(k => pick(v[k]).length);
    for (const card of list) {
      const ul = elementOf(card).querySelector('.catalogue-tags--compact');
      if (!ul) continue;
      let saved = tagsSaved.get(ul);
      if (!saved) { if (!filtered) continue; tagsSaved.set(ul, saved = {key: '', nodes: [...ul.children]}); }
      if (saved.key === key) continue;
      saved.key = key;
      const back = () => { if (ul.firstChild !== saved.nodes[0]) ul.replaceChildren(...saved.nodes); };
      // Las edades no van en la tarjeta: con una elegida basta «Infantil y juvenil».
      const chosen = k => pick(v[k]).filter(x => !x.startsWith('edad-')), deepest = ['sub', 'gen', 'tipo', 'grande'].find(k => chosen(k).length);
      const says = saved.nodes.some(li => { const q = new URLSearchParams((li.querySelector('a')?.getAttribute('href') || '').split('#')[1] || ''); return deepest && ['grande', 'tipo', 'gen', 'sub'].every(k => !chosen(k).length || chosen(k).includes(q.get(k))); });
      const route = filtered && deepest && !says ? cardRoutes(card).find(r => catalogueRules.routeOk(r, v, ROUTE_FACETS)) : null;
      if (!route) { back(); continue; }
      const trail = [], chips = [];
      for (const k of ['grande', 'tipo', 'gen', 'sub']) {
        const value = pick(v[k]).find(x => route[k].includes(x)) || (k === 'sub' ? '' : route[k][0]);
        if (!value) break;
        trail.push([k, value]);
        if (!value.startsWith('edad-')) chips.push({k, name: ROUTE_NAMES[k].get(value) || value, href: '/recomendaciones/#' + new URLSearchParams(trail)});
      }
      // Dos como mucho y la elegida siempre: con ella la que la acompaña (género y subgénero), si cabe.
      const at = Math.max(0, chips.findIndex(c => c.k === deepest)), own = chips[at], next = chips[at + 1], up = at > 1 ? chips[at - 1] : null;
      const pair = deepest === 'grande' && next ? [own, next] : up ? [up, own] : next ? [own, next] : [own];
      const shown = pair.reduce((n, c) => n + c.name.length, 0) > TAG_CHARS ? [own] : pair, family = saved.nodes[0]?.querySelector('a')?.dataset.genero;
      ul.replaceChildren(...shown.map(c => { const li = document.createElement('li'), a = document.createElement('a'); a.href = c.href; if (family) a.dataset.genero = family; a.textContent = c.name; li.append(a); return li; }));
    }
  };
  const formatDiscounts = card => (card.dataset.formatDiscounts || '').split(' ').filter(Boolean).map(x => x.split(':')).filter(([, , checked]) => readingOffers.current(checked)).map(([formato, pct]) => ({formato, pct: Number(pct)}));

  // Lo calculado de cada tarjeta (fechas, rutas, categorías) va en la propia tarjeta
  let marketEpoch = 0;
  const memoFor = card => card.memo || (card.memo = {});
  const cardCategories = card => { const m = memoFor(card); return m.cats || (m.cats = catalogueRules.categories(card.dataset)); };
  const cardGroups = card => { const m = memoFor(card); return m.groups || (m.groups = catalogueRules.groups(card.dataset)); };
  // «Solo mostrar» (David, 21/12): casillas arriba que reflejan las de «Tipo de libro»; se suman y sin ninguna sale todo.
  const showOnly = [...root.querySelectorAll('input[data-show-only]')];
  // La fila de grupos grandes (data-facet-for="grande") usa el mismo mecanismo con su grupo oculto del panel.
  const groupBox = (value, facet = 'grupo') => boxesOf(facet).find(b => b.value === value);
  const chipBox = s => groupBox(s.value, s.dataset.facetFor || 'grupo');
  const syncShowOnly = () => { for (const s of showOnly) { const b = chipBox(s); s.checked = Boolean(b?.checked); } };
  const hideBoxes = [...root.querySelectorAll('input[data-ocultar]')], hiddenField = root.querySelector('[data-filter="sin"]');
  function syncHidden(v) {
    const off = new Set((v.sin || '').split('|'));
    for (const box of hideBoxes) box.checked = !box.value.split(' ').every(g => off.has(g));
  }
  for (const box of hideBoxes) box.addEventListener('change', () => {
    const own = box.value.split(' '), off = (hiddenField.value || '').split('|').filter(t => t && !own.includes(t));
    hiddenField.value = [...off, ...(box.checked ? [] : own)].join('|');
    touched = true;
    if (hydrated) applyStep(); else previewState();
  });
  root.querySelector('[data-catalogue-filters]')?.addEventListener('reset', () => { for (const f of root.querySelectorAll('[data-filter="sin"], [data-filter="solo"]')) f.value = ''; });
  // Categorías en cascada, como en Pasajes (David, 22/12; árbol D6 23/12, ADR 0012)
  const tiposDe = new Map();
  for (const r of routeTable) for (const g of r.grande) { if (!tiposDe.has(g)) tiposDe.set(g, new Set()); r.tipo.forEach(t => tiposDe.get(g).add(t)); }
  const skipTipo = g => (tiposDe.get(g)?.size || 0) <= 1;
  // Orden fijo de un nivel (las edades, de menor a mayor); el resto, alfabético (maqueta 4).
  const fixedOrder = k => { const list = routeData?.orden?.[k]; return Array.isArray(list) ? list : []; };
  const orderRank = (k, v) => { const i = fixedOrder(k).indexOf(v); return i < 0 ? Infinity : i; };
  const ROUTE_ORDER = ['grande', 'tipo', 'gen', 'sub'];
  const routeBoxes = k => boxesOf(k).slice();
  const checkedIn = k => routeBoxes(k).filter(b => b.checked);
  const tipoNames = new Set((routeData?.names?.tipo || []).map(x => x[1]));
  // «Sociología (Sociedad)»: el tipo entre paréntesis sobra dentro de la cascada, que ya lo lleva en el camino.
  const routeName = b => { const t = b.nextElementSibling?.textContent || b.value; return t.replace(/\s\(([^)]+)\)$/, (m, x) => tipoNames.has(x) ? '' : m); };
  const clearFrom = k => { const from = ROUTE_ORDER.indexOf(k); for (const b of boxes) if (ROUTE_ORDER.indexOf(b.dataset.facet) >= from) b.checked = false; };
  const grandRow = root.querySelector('.catalogue-show-only--grandes');
  // Maqueta 4 (David, 23/12): 8 grupos fijos arriba. Un botón marca el primer tipo de su grupo; los demás tipos del
  // grupo (data-route-siblings: Poesía y Teatro en Novela) salen como hijos suyos en la cascada, detrás de sus géneros.
  const routeGroups = new Map();
  for (const s of showOnly) {
    if (s.dataset.facetFor !== 'grande') continue;
    const g = {main: s.value, name: s.dataset.routeGroup || '', siblings: (s.dataset.routeSiblings || '').split(' ').filter(Boolean)};
    for (const t of [g.main, ...g.siblings]) routeGroups.set(t, g);
  }
  const groupBoxes = s => { const g = routeGroups.get(s.value); return (g && s.dataset.facetFor === 'grande' ? [g.main, ...g.siblings] : [s.value]).map(v => groupBox(v, s.dataset.facetFor || 'grupo')).filter(Boolean); };
  let cascade = null, cascadeFocus = '', cascadeOpen = false, shownRoute = '', kidsRoute = null, paintedCascade = '';
  // El camino elegido cambia en el mismo toque; sus géneros, con la lista: apply() ya tiene los libros elegidos y contar de
  // qué género es cada uno son milésimas. Esperaban al recuento de todo el panel y, 1-2 s después, empujaban la lista (26/12).
  const previewCascade = v => {
    const route = JSON.stringify(ROUTE_ORDER.map(k => v[k]));
    if (route !== shownRoute) { shownRoute = route; renderCascade(true); }
  };
  // Primera pulsación (29/12): lo que sale al pulsar cada botón de arriba viene ya hecho (tarjetas/inicio-<tipo>.json, lo
  // escribe catalogue_first_tap_files) y se pinta sin el índice. Al llegar este, apply() da lo mismo y no repinta nada.
  // En la vista Kindle, lo mismo con su casilla Kindle+ (inicio-kindle-unlimited.json).
  const tapFacet = formatPage === 'ebook' ? 'suscripcion' : 'grande';
  const tapSlugs = new Set(!root.dataset.catalogueIndex || HUB ? [] : formatPage === 'ebook' ? boxesOf(tapFacet).map(b => b.value).filter(x => x === 'kindle-unlimited')
    : !formatPage && grandRow && location.pathname === BASE ? showOnly.filter(s => s.dataset.facetFor === 'grande').map(s => s.value) : []);
  const tapFiles = new Map(), tapCards = new Map(), tapKey = v => JSON.stringify({...v, [tapFacet]: []});
  // tapBase: los filtros sin tocar. tapShown: el tipo pintado. tapLive: la lista ya es la de los filtros marcados.
  // startKey: los filtros de la página tal como llega; con ellos la lista ya es la buena y no hay nada que esperar.
  let tapBase = '', tapShown = '', tapLive = false, tapPage = 1, tapSaved = null, startKey = '', startCount = '', waitTimer = 0;
  const tapFile = (slug, priority = 'low') => {
    if (!tapSlugs.has(slug)) return null;
    let file = tapFiles.get(slug);
    if (!file) {
      tapFiles.set(slug, file = {data: null, els: null});
      fetch('/recomendaciones/tarjetas/inicio-' + slug + '.json?v=' + encodeURIComponent(root.dataset.catalogueVersion), {priority, signal: AbortSignal.timeout(20000)})
        .then(r => { if (!r.ok) throw new Error('First tap unavailable'); return r.json(); })
        .then(data => {
          if (data?.version !== root.dataset.catalogueVersion || (tapFacet === 'grande' ? data.nivel !== (skipTipo(slug) ? 'gen' : 'tipo') : !Array.isArray(data.tarjetas))) throw new Error('First tap changed');
          file.data = data;
          if (tapBase && !hydrated && !staticFallback && boxesOf(tapFacet).some(b => b.checked && b.value === slug)) previewState();
        }).catch(() => tapFiles.delete(slug));
    }
    return file;
  };
  const tapWait = () => {
    tapLive = false; setBusy('indice', true); clearTimeout(waitTimer);
    waitTimer = setTimeout(() => { const count = countLine(); if (count && busy.has('indice') && !tapLive && !hydrated && !staticFallback) count.textContent = 'Buscando…'; }, 400);
  };
  // ¿Los filtros piden una lista distinta de la que trae la página? Abrir un grupo o enfocar el buscador no la cambia, y
  // atenuarla entonces parecía una recarga (David, 01/01).
  const listPending = v => JSON.stringify(v) !== startKey || new URLSearchParams(location.hash.slice(1)).has('pagina');
  const waitIfPending = v => {
    if (hydrated || staticFallback || tapLive) return;
    if (listPending(v)) { tapWait(); return; }
    clearTimeout(waitTimer); setBusy('indice', false);
    const count = countLine(); if (count && startCount) count.textContent = startCount;
  };
  // Primera búsqueda (31/12): los libros con una palabra que empieza por lo escrito vienen en tarjetas/buscar-<tres letras>.json
  // (catalogue_search_files), ya en su orden. Se enseñan los más pertinentes sin esperar a los textos de todo el catálogo;
  // después apply() da la lista entera, que empieza por los mismos.
  const searchFiles = new Map(), searchStart = word => /^[a-z0-9]{3}/.exec(word)?.[0] || '';
  const searchFile = start => {
    let job = searchFiles.get(start);
    if (!job) {
      job = fetch('/recomendaciones/tarjetas/buscar-' + start + '.json?v=' + encodeURIComponent(root.dataset.catalogueVersion), {priority: 'high', signal: AbortSignal.timeout(20000)})
        .then(r => { if (!r.ok) throw new Error('Search start unavailable'); return r.json(); })
        .then(data => { if (data?.version !== root.dataset.catalogueVersion) throw new Error('Search start changed'); return data; });
      job.catch(() => searchFiles.delete(start));
      searchFiles.set(start, job);
    }
    return job;
  };
  // Filas de ese fichero que encabezan la búsqueda, o null si por este camino pueden faltar libros.
  const searchLead = (data, word, terms, raw) => {
    if (data.comunes.some(w => w.startsWith(word))) return null;
    const least = data.palabras.some(w => w.startsWith(word)) ? 4 : 0, asked = askedOf(terms), found = [], rows = [];
    for (const [id, title, author, seal, file] of data.libros) {
      const card = new Card({title, author, publisher: data.sellos[seal]});
      if (!terms.every(([term, flat]) => searchOf(card).includes(term) || (flat && compactOf(card).includes(flat)))) continue;
      found.push([card, id, title, file]);
    }
    const series = isSeries(found.map(([card]) => card), asked);
    for (const [card, id, title, file] of found) {
      const score = relevance(card, terms, raw, false, asked, series);
      if (score > least) rows.push({id, title, file, score});
    }
    return rows.sort((a, b) => b.score - a.score).slice(0, pageSize);
  };
  let searchJob = 0, searchById = null;
  const searchCard = ({id, title, file}, priority) => {
    if (fullCards) {
      searchById ??= new Map(fullCards.map(card => [card.dataset.bookId, card]));
      const card = searchById.get(id); if (!card) return null;
      const lazy = lazyCards.get(card); if (lazy?.page && !lazy.promise) lazy.shard = file;
      return {el: elementOf(card), done: materialize(card, priority)};
    }
    let li = cards.find(card => card.dataset.bookId === id)?.el || tapCards.get(id);
    if (li?.firstChild) return {el: li};
    if (!li) {
      li = document.createElement('li'); li.className = 'catalogue-card'; li.style.minHeight = '14rem';
      dress(li, {catalogueBook: '', card: 'libro', bookId: id}); tapCards.set(id, li);
    }
    return {el: li, done: shardHtml(file, priority).then(own => {
      if (!li.firstChild) fillCard(li, own.get(id));
      const card = fullCards?.find(c => c.el === li); if (card) lazyCards.delete(card);
    }).catch(() => { if (li.firstChild) return; const h3 = document.createElement('h3'); h3.textContent = title; li.append(h3); })};
  };
  const previewSearch = async v => {
    const job = ++searchJob, grid = gridBox();
    if (!v.q || !tapBase || !grid || staticFallback || syncing || (hydrated && searchWarmed && !textsMissing)) return;
    const estado = JSON.parse(tapBase).estado;
    if (tapKey({...v, q: '', estado: v.estado === 'todos' ? estado : v.estado}) !== tapBase || formatPage || v.grande.length || (!touched && new URLSearchParams(location.hash.slice(1)).has('pagina'))) return;
    const terms = queryOf(v), word = terms.map(([term]) => term).filter(searchStart).sort((a, b) => b.length - a.length)[0];
    if (!word || terms.some(([term]) => /^97[89]\d/.test(term))) return;
    try {
      // El fichero se pide con la tercera letra; se pinta al dejar de teclear.
      const [data] = await Promise.all([searchFile(searchStart(word)), new Promise(done => setTimeout(done, 180))]);
      if (job !== searchJob) return;
      const rows = searchLead(data, word, terms, v.q.toLocaleLowerCase('es').split(NO_WORD).filter(Boolean));
      if (!rows?.length) return;
      const page = rows.map((row, i) => searchCard(row, i < LEAD ? 'high' : 'low')).filter(Boolean), els = page.map(x => x.el);
      const mark = () => { if (job === searchJob) markHits(els, terms); };
      await Promise.race([Promise.all(page.slice(0, LEAD).map(x => x.done)), new Promise(done => setTimeout(done, LEAD_WAIT))]);
      if (job !== searchJob) return;
      if (!hydrated && !tapSaved) tapSaved = {els: [...grid.children], texts: ['count', 'refine-count', 'apply'].map(name => root.querySelector('[data-catalogue-' + name + ']')?.textContent)};
      if (els.length !== grid.children.length || els.some((el, i) => grid.children[i] !== el)) grid.replaceChildren(...els);
      for (const el of els) el.hidden = false;
      tapShown = 'buscar'; tapPage = 1;
      const empty = root.querySelector('[data-catalogue-empty]'); if (empty) empty.hidden = true;
      root.querySelector('[data-catalogue-pagination]')?.remove(); if (staticNav) staticNav.hidden = true;
      root.dataset.cataloguePreview = v.q; setBusy('indice', false);
      mark(); void Promise.all(page.map(x => x.done)).then(mark);
    } catch { /* sin fichero para ese comienzo, o de otra versión: se espera a la búsqueda completa */ }
  };
  const tapPager = base => { root.querySelector('[data-catalogue-pagination]')?.remove(); if (staticNav) staticNav.hidden = !base; renderPrePager(); };
  // Verdadero si la lista queda ya como la dejaría apply().
  const previewTap = v => {
    if (!tapBase) return false;
    const pure = tapKey(v) === tapBase && v[tapFacet].length < 2 && (touched || !new URLSearchParams(location.hash.slice(1)).has('pagina'));
    const slug = pure ? v[tapFacet][0] || '' : '', file = slug ? tapFile(slug, 'high') : null, grid = gridBox();
    tapPage = 1;
    if (!grid || !pure || (slug && !file?.data)) { tapLive = false; void previewSearch(v); return false; }
    searchJob++; delete root.dataset.cataloguePreview;
    const at = name => root.querySelector('[data-catalogue-' + name + ']'), texts = ['count', 'refine-count', 'apply'];
    if (!tapSaved) { if (!slug) return false; tapSaved = {els: [...grid.children], texts: texts.map(name => at(name)?.textContent)}; }
    if (tapShown !== slug || !slug) {
      if (slug && !file.els) {
        const own = new Map(cards.map(card => [card.dataset.bookId, card.el])), box = document.createElement('template');
        box.innerHTML = file.data.tarjetas.join('');
        file.els = [...box.content.children].map(li => {
          const id = li.dataset.bookId, kept = own.get(id) || tapCards.get(id);
          if (kept?.firstChild) return kept;
          pruneOffers(li); renderNovelty(li); tapCards.set(id, li);
          return li;
        });
      }
      const els = slug ? file.els : tapSaved.els;
      if (formatPage) modeCards(els, formatPage);
      routeTags(els.map(cardFromElement), v);
      grid.replaceChildren(...els);
      tapShown = slug;
    }
    if (slug && tapFacet === 'grande') {
      mountRoute(file.data.nivel);
      for (const [value, , n] of routeData.names.grande) { const label = routeBoxes('grande').find(b => b.value === value)?.closest('label'); if (label && !label.dataset.count) label.dataset.count = n || 0; }
      shownRoute = JSON.stringify(ROUTE_ORDER.map(k => v[k]));
      renderCascade(false, () => new Map(Object.entries(file.data.hijos)));
    } else previewCascade(v);
    const said = slug ? [noun(file.data.total), '· 1 activo', 'Ver ' + noun(file.data.total)] : tapSaved.texts;
    texts.forEach((name, i) => { const el = at(name); if (el) el.textContent = said[i]; });
    const empty = at('empty'); if (empty) empty.hidden = true;
    tapPager(!slug);
    // La dirección cambia ya: quien abre una ficha y vuelve encuentra su filtro.
    saveUrl(v, touched);
    tapLive = true; setBusy('indice', false);
    return true;
  };
  // Con el índice aún en camino: la categoría elegida, sus casillas y el conmutador se ven ya; la lista llega después.
  const previewState = () => { const v = values(); syncShowOnly(); if (!previewTap(v)) { waitIfPending(v); previewCascade(v); } for (const a of root.querySelectorAll('[data-catalogue-view]')) markView(a, effectiveView(v)); };
  const chooseRoute = (k, value) => {
    const box = routeBoxes(k).find(b => b.value === value); if (!box) return;
    clearFrom(k); box.checked = true; cascadeOpen = false; cascadeFocus = 'children';
    box.dispatchEvent(new Event('change', {bubbles: true}));
  };
  // Cada filtro deja su paso en el historial: «Atrás» lo deshace en vez de salir de la página.
  const applyStep = () => { currentPage = 1; editing = null; pushNext = true; apply(); pushNext = false; };
  const applyRoute = () => { currentPage = 1; if (!hydrated) { touched = true; previewState(); return; } applyStep(); };
  const dropRoute = k => { clearFrom(k); cascadeOpen = false; cascadeFocus = 'chips'; applyRoute(); };
  // Quitar Poesía o Teatro (hermanos dentro de Novela) vuelve a Novela, no a todo el catálogo (David, 22/12).
  const dropToGroup = main => {
    const box = routeBoxes('grande').find(b => b.value === main); if (!box) { dropRoute('grande'); return; }
    clearFrom('grande'); box.checked = true; cascadeOpen = false; cascadeFocus = 'chips'; applyRoute();
  };
  function renderCascade(counting = false, countOf = null) {
    if (!grandRow || !routeData) return;
    if (!cascade) {
      cascade = document.createElement('div'); cascade.className = 'catalogue-cascade'; cascade.dataset.catalogueCascade = '';
      grandRow.after(cascade);
    }
    const chosen = ROUTE_ORDER.flatMap(k => checkedIn(k).map(b => ({k, b})));
    const grandes = checkedIn('grande');
    const seq = grandes.length ? ['grande', ...(grandes.every(b => skipTipo(b.value)) ? [] : ['tipo']), 'gen', 'sub'] : ['tipo', 'gen', 'sub'];
    const deepest = seq.reduce((at, k, i) => checkedIn(k).length ? i : at, -1);
    const next = chosen.length ? seq[deepest + 1] : null;
    // Hijos en orden alfabético (maqueta 4: «géneros alfabéticos en todos los niveles»), salvo los de orden fijo (edades).
    const counted = next && countOf ? countOf(next) : null;
    const kidsOf = (k, from = null) => routeBoxes(k).map(b => ({k, b, n: from ? from.get(b.value) || 0 : Number(b.closest('label')?.dataset.count) || 0})).filter(o => o.n > 0 && !o.b.checked);
    const kids = next && !counting ? kidsOf(next, counted).sort((a, b) => (orderRank(next, a.b.value) - orderRank(next, b.b.value)) || routeName(a.b).localeCompare(routeName(b.b), 'es')) : [];
    // Los otros tipos del grupo, detrás de los géneros y siempre a la vista (no cuentan para «Ver todos»).
    const group = grandes.length === 1 ? routeGroups.get(grandes[0].value) : null, onlyGrande = chosen.every(o => o.k === 'grande');
    const siblings = !counting && onlyGrande && group && group.main === grandes[0].value ? kidsOf('grande').filter(o => group.siblings.includes(o.b.value)).sort((a, b) => group.siblings.indexOf(a.b.value) - group.siblings.indexOf(b.b.value)) : [];
    if (!counting) kidsRoute = shownRoute;
    // Lo mismo que ya se ve no se vuelve a crear: el botón que se está tocando (o tiene el foco) sigue siendo el mismo.
    const painted = counting ? '' : JSON.stringify([chosen.map(o => o.b.value), [...kids, ...siblings].map(o => [o.b.value, o.n]), cascadeOpen]);
    if (painted && painted === paintedCascade && !cascadeFocus) return;
    paintedCascade = painted;
    const height = counting ? (cascade.hidden ? grandRow : cascade).offsetHeight : 0;
    grandRow.hidden = chosen.length > 0;
    cascade.style.minHeight = height ? height + 'px' : '';
    const hadFocus = cascade.contains(document.activeElement);
    cascade.replaceChildren(); cascade.hidden = !chosen.length;
    if (!chosen.length) { if (hadFocus || cascadeFocus) grandRow.querySelector('input:not(:disabled)')?.focus({preventScroll: true}); cascadeFocus = ''; return; }
    const path = document.createElement('ul'); path.className = 'catalogue-cascade__path'; path.setAttribute('aria-label', 'Categoría elegida');
    const addChip = (text, k, last, drop = () => dropRoute(k)) => {
      const li = document.createElement('li'), chip = document.createElement('button'), label = document.createElement('span'), x = document.createElement('span');
      chip.type = 'button'; chip.className = 'catalogue-chip catalogue-cascade__chip'; chip.setAttribute('aria-label', 'Quitar ' + text + (last ? '' : ' y lo que cuelga de ahí'));
      label.textContent = text; x.className = 'catalogue-chip__x'; x.setAttribute('aria-hidden', 'true'); x.textContent = '×';
      chip.append(label, x); chip.addEventListener('click', drop);
      li.append(chip); path.append(li);
    };
    // Poesía o Teatro elegidos desde Novela: el camino empieza por el grupo (Novela › Poesía › …).
    if (group && group.main !== grandes[0].value && group.name) addChip(group.name, 'grande', false);
    for (const {k, b} of chosen) addChip(routeName(b), k, k === 'sub', k === 'grande' && group && group.name && group.main !== b.value ? () => dropToGroup(group.main) : undefined);
    cascade.append(path);
    if (kids.length || siblings.length) {
      const row = document.createElement('ul'), LIMIT = 12; row.className = 'catalogue-cascade__kids';
      row.setAttribute('aria-label', 'Dentro de ' + (siblings.length && group.name ? group.name : routeName(chosen[chosen.length - 1].b)));
      const addKid = o => {
        const li = document.createElement('li'), btn = document.createElement('button'), small = document.createElement('small');
        btn.type = 'button'; btn.className = 'catalogue-cascade__kid'; btn.textContent = routeName(o.b);
        if (o.k === 'grande') btn.dataset.routeSibling = o.b.value;
        small.textContent = fmt(o.n); btn.append(' ', small);
        btn.addEventListener('click', () => chooseRoute(o.k, o.b.value));
        li.append(btn); row.append(li);
      };
      kids.forEach((o, i) => { if (i < LIMIT || cascadeOpen) addKid(o); });
      if (kids.length > LIMIT) {
        const li = document.createElement('li'), more = document.createElement('button');
        more.type = 'button'; more.className = 'catalogue-cascade__more'; more.setAttribute('aria-expanded', String(cascadeOpen));
        more.textContent = cascadeOpen ? 'Ver menos' : 'Ver todos (' + kids.length + ')';
        more.addEventListener('click', () => { cascadeOpen = !cascadeOpen; cascadeFocus = 'more'; renderCascade(); });
        li.append(more); row.append(li);
      }
      siblings.forEach(addKid);
      cascade.append(row);
    }
    const chips = [...cascade.querySelectorAll('.catalogue-cascade__chip')];
    const target = cascadeFocus === 'more' ? cascade.querySelector('.catalogue-cascade__more') : cascadeFocus === 'children' ? cascade.querySelector('.catalogue-cascade__kid') || chips.pop() : (cascadeFocus === 'chips' || hadFocus) ? chips.pop() : null;
    if (target) target.focus({preventScroll: true});
    if (!counting) cascadeFocus = '';
  }
  // Al quitar «Infantil y juvenil ×» la fila de grupos aparece justo debajo del cursor (y al elegir uno, sus géneros)
  let routeTap = null, repeated = false;
  const onRoute = event => event.target.closest?.('.catalogue-cascade, .catalogue-show-only--grandes');
  root.addEventListener('pointerdown', event => {
    repeated = Boolean(routeTap && event.timeStamp < routeTap.until && Math.hypot(event.clientX - routeTap.x, event.clientY - routeTap.y) < 24);
  }, {capture: true, passive: true});
  root.addEventListener('click', event => {
    if (!event.detail) return;
    if (repeated) { event.preventDefault(); event.stopPropagation(); return; }
    if (!onRoute(event)) return;
    const tap = routeTap = {x: event.clientX, y: event.clientY, until: Infinity};
    requestAnimationFrame(() => setTimeout(() => { tap.until = performance.now() + 700; }, 0));
  }, true);
  // La fila de grupos es la raíz de la cascada: elegir uno deja solo ese (ya no se suman).
  await ceder();
  showOnly.forEach(s => s.addEventListener('change', () => {
    if ((s.dataset.facetFor || 'grupo') === 'grande') { if (s.checked) chooseRoute('grande', s.value); else dropRoute('grande'); return; }
    const b = chipBox(s); if (!b) return; b.checked = s.checked; b.dispatchEvent(new Event('change', {bubbles: true}));
  }));
  // Fila de grupos en 2 líneas como mucho (fila 004, 24/12): esconde por el final los chips que no caben para que
  // «Ver todas» (el último) quede siempre a la vista. El CSS ya recorta a 2 líneas, así que esconder no mueve nada (CLS 0).
  // Medir obliga a recolocar la página entera: solo se repite si cambian el ancho o la letra. Hacerlo en cada toque costaba
  // más que filtrar (330-540 ms con CPU 4x, 29/12).
  let fitted = false;
  function fitGrandRow() {
    if (fitted || !grandRow || grandRow.hidden) return;
    fitted = true;
    const all = grandRow.querySelector('.catalogue-show-only__all');
    const chips = [...grandRow.querySelectorAll('label.catalogue-show-only__item')];
    chips.forEach(c => { c.hidden = false; });
    const rows = () => new Set([...chips.filter(c => !c.hidden), all].filter(Boolean).map(el => Math.round(el.offsetTop))).size;
    if (rows() <= 2) return;
    // Por mitades: cada medida obliga a recalcular la página, y quitarlas de una en una eran 23 recálculos (0,7 s en un móvil medio).
    let fits = 1, over = chips.length;
    while (over - fits > 1) {
      const mid = (fits + over) >> 1;
      chips.forEach((c, i) => { c.hidden = i >= mid; });
      if (rows() <= 2) fits = mid; else over = mid;
    }
    chips.forEach((c, i) => { c.hidden = i >= fits; });
  }
  let fitQueued = false;
  const queueFit = () => { if (fitQueued) return; fitQueued = true; requestAnimationFrame(() => { fitQueued = fitted = false; fitGrandRow(); }); };
  window.addEventListener('resize', queueFit);
  document.fonts?.ready.then(queueFit);
  fitGrandRow();

  const cardDates = card => { const m = memoFor(card); return m.dates || (m.dates = catalogueRules.dates(card.dataset)); };
  const releasedBy = (card, day) => catalogueRules.releasedBy(card.dataset, day, cardDates(card), lowerOf(card));
  const upcomingBy = (card, day) => catalogueRules.upcomingBy(card.dataset, day, cardDates(card), lowerOf(card));
  const hasReleased = card => { const m = memoFor(card), day = today(); if (m.relDay !== day) { m.relDay = day; m.rel = releasedBy(card, day); m.upc = upcomingBy(card, day); } return m.rel; };
  const hasUpcoming = card => { hasReleased(card); return memoFor(card).upc; };

  const inWeek = s => catalogueRules.inWeek(s, today());
  const isFresh = card => catalogueRules.freshBy(card.dataset, today(), cardDates(card));

  const effectiveView = catalogueRules.view;
  // Conmutador «Incluir próximamente» (20/12): encendido con todos o próximos; al pulsarlo alterna publicados ↔ todos.
  const isToggle = a => a.hasAttribute('data-catalogue-toggle'), toggleOn = view => view === 'todos' || view === 'proximos';
  const viewTarget = (a, view) => isToggle(a) ? (toggleOn(view) ? 'publicados' : 'todos') : a.dataset.catalogueView;
  const markView = (a, view) => { if (isToggle(a)) a.setAttribute('aria-checked', String(toggleOn(view))); else if (a.dataset.catalogueView === view) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); };
  const estadoOk = (card, v) => catalogueRules.viewOk(effectiveView(v), () => hasReleased(card), () => hasUpcoming(card), () => isFresh(card));

  const freshDate = card => (card.dataset.dates === undefined ? [card.dataset.published || ''] : cardDates(card)).filter(inWeek).sort().pop() || '';
  // Los digitales, solo los del índice: el generador ya dejó uno por producto (digitales_repetidos).
  const cardFormats = card => { const m = memoFor(card); if (m.formatsEpoch !== marketEpoch) { m.formatsEpoch = marketEpoch; m.formats = new Set([...(card.dataset.formats || '').split(' '), ...offersFor(card.dataset.bookId).map(o => o.formato).filter(f => f !== 'ebook' && f !== 'audiolibro')]); } return m.formats; };

  const pruneOffers = readingOffers.prune;
  const matchingOffers = (card, v) => [...offersFor(card.dataset.bookId).map(o => ({formato: o.formato, pct: discount(o)})), ...formatDiscounts(card)].filter(o => (!priceFormats(v).length || priceFormats(v).includes(o.formato)) && (!v.descuento || o.pct >= Number(v.descuento)));

  const ratingOk = (card, v) => { if (!v.valoracion) return true; const r = ratingFor(card.dataset.bookId)?.puntuacion; return r != null && (v.valoracion === 'menos-3' ? r < 3 : r >= Number(v.valoracion)); };

  const formatPrices = card => { const m = memoFor(card), raw = card.dataset.formatPrices; if (!m.prices || m.pricesRaw !== raw) { m.pricesRaw = raw; m.prices = catalogueRules.formatPrices(card.dataset); } return m.prices; };

  const priceFormats = v => v.precio_formato ? [v.precio_formato] : pick(v.formato);
  const priceOf = (card, formats) => { const prices = [...formatPrices(card)].filter(([f]) => !formats.length || formats.includes(f)).map(([, c]) => c); return prices.length ? Math.min(...prices) : null; };
  const priceOk = (card, v) => {
    if (!v.precio_min && !v.precio_max) return true;
    const min = v.precio_min ? Math.round(Number(v.precio_min) * 100) : 0, max = v.precio_max ? Math.round(Number(v.precio_max) * 100) : Infinity, formats = priceFormats(v);
    return [...formatPrices(card)].some(([f, c]) => (!formats.length || formats.includes(f)) && c >= min && c <= max);
  };
  const fillCard = (card, html) => { card.style.minHeight = ''; card.innerHTML = html; pruneOffers(card); renderNovelty(card); };
  // Lo que se ve sin desplazarse: se pide primero y la lista no cambia hasta que está.
  const LEAD = matchMedia('(max-width:900px)').matches ? 4 : 8, LEAD_WAIT = 10000, SHARDS_PER_PAGE = 5;
  // De dónde sale cada tarjeta: de su página estática si de ella salen muchas (o ya está bajada) y, si no, de su fichero
  // por género. Una página pesa como cinco ficheros.
  const planCards = page => {
    const of = shards(), wanted = new Map();
    if (of) for (const card of page) { const lazy = lazyCards.get(card); if (lazy && lazy.page && !lazy.promise) { if (!wanted.has(lazy.page)) wanted.set(lazy.page, new Set()); wanted.get(lazy.page).add(of.get(card)); } }
    // Con la mitad del índice por llegar no se sabe el fichero de cada tarjeta: antes que bajar 20 páginas enteras
    // (900 KB) se espera a esa mitad, que ya viene de camino (31/12).
    const far = card => { const lazy = lazyCards.get(card); return lazy && lazy.page && !lazy.promise && !pageCache.has(lazy.page) ? lazy.page : 0; };
    const hold = !of && restCols && routeData && Number(root.dataset.catalogueTarjetas) > 0 && new Set(page.map(far).filter(Boolean)).size > SHARDS_PER_PAGE;
    return page.map((card, i) => {
      const lazy = lazyCards.get(card);
      if (lazy && lazy.page && !lazy.promise) lazy.shard = of && !pageCache.has(lazy.page) && wanted.get(lazy.page).size < SHARDS_PER_PAGE ? of.get(card) : undefined;
      return materialize(card, i < LEAD ? 'high' : 'low', hold && far(card) > 0);
    });
  };
  const materialize = (card, priority = 'auto', hold = false) => {
    const lazy = lazyCards.get(card);
    if (lazy === undefined) return;
    const el = elementOf(card);
    if (typeof lazy === 'string') { lazyCards.delete(card); fillCard(el, lazy); return; }
    if (lazy.promise) return lazy.promise;
    el.style.minHeight = '14rem';
    const fromPage = () => pageHtml(lazy.page), id = card.dataset.bookId;
    const fromShard = shard => shard === undefined ? fromPage() : shardHtml(shard, priority).then(cards => cards.has(id) ? cards : fromPage(), fromPage);
    const source = hold ? addRest().then(() => fromShard(shards()?.get(card)), fromPage) : fromShard(lazy.shard);
    return lazy.promise = source.then(cards => {
      const html = cards.get(card.dataset.bookId);
      if (html === undefined) throw new Error('Card missing');
      lazyCards.delete(card); fillCard(el, html);
    }).catch(() => {
      lazy.promise = null; el.style.minHeight = '';
      if (!el.firstChild) { const title = document.createElement('h3'); title.textContent = card.dataset.title || 'ISBN ' + (card.dataset.isbn || ''); el.append(title); }
    });
  };
  // Huella de las entradas del mercado que valen ahora (sus posiciones en cada lista)
  let marketSeen = '', marketAdopted = 0;
  function renderMarket() {
    offersIndex = new Map(); ratingsIndex = new Map(); ranksIndex = new Map();
    let sig = 0;
    const hit = i => { sig = (Math.imul(sig, 31) + i + 1) | 0; return true; };
    const validIn = (list, ok) => { sig = (Math.imul(sig, 31) + 0x9e3779b9) | 0; return list.filter((x, i) => ok(x) && hit(i)); };
    for (const r of validIn(market.sales_ranks, validRank)) if (!ranksIndex.has(r.libro_id) || ranksIndex.get(r.libro_id).posicion > r.posicion) ranksIndex.set(r.libro_id, r);
    for (const offer of validIn(market.offers, validOffer)) {
      if (!offersIndex.has(offer.libro_id)) offersIndex.set(offer.libro_id, []);
      offersIndex.get(offer.libro_id).push(offer);
    }
    const priority = {goodreads: 0, amazon: 1, hardcover: 2, google_books: 3};
    for (const rating of validIn(market.ratings, validRating).sort((a, b) => priority[ratingSource(a)] - priority[ratingSource(b)])) {
      if (!ratingsIndex.has(rating.libro_id)) ratingsIndex.set(rating.libro_id, []);
      ratingsIndex.get(rating.libro_id).push(rating);
    }
    const seen = [marketAdopted, market.sales_ranks.length, market.offers.length, market.ratings.length, sig].join(':'), changed = seen !== marketSeen;
    if (changed) { marketSeen = seen; marketEpoch++; }

    for (const f of root.querySelectorAll('[data-market-control]')) {
      f.disabled = !(f.dataset.marketControl === 'offers' && hasDiscounts) && !market[f.dataset.marketControl].some(f.dataset.marketControl === 'offers' ? validOffer : validRating);
      f.closest('label').hidden = f.disabled;
    }

    // Solo miran ofertas las tarjetas que tienen alguna (antes se creaban 26.000 listas vacías en cada refresco).
    // Sin el resto del índice no se sabe el mayor descuento: las opciones siguen como estaban hasta que llega (addRest).
    // Se deja de mirar al llegar a la opción más alta: recorrer los 41.000 libros enteros bloqueaba el primer filtro (31/12).
    if (!restCols) {
      const options = [...root.querySelectorAll('[data-filter="descuento"] option')].filter(o => o.value), top = Math.max(0, ...options.map(o => Number(o.value)));
      let best = 0;
      for (const card of cards) {
        if (best >= top) break;
        if (card.dataset.formatDiscounts || offersIndex.has(card.dataset.bookId)) for (const o of matchingOffers(card, {})) if (o.pct > best) best = o.pct;
      }
      for (const o of options) o.disabled = !readingOffers.pending && Number(o.value) > best;
    }
    // «Mejor valorados» ordena por la nota de Amazon de los últimos 30 días (compareRatings): sin ninguna, no se ofrece.
    const valid = {offers: validOffer, ratings: r => validRating(r) && r.fuente === 'amazon' && fresh(r, 720), sales_ranks: validRank};
    for (const o of root.querySelectorAll('[data-sort-market]')) { const k = o.dataset.sortMarket; o.disabled = !market[k]?.some(valid[k]); o.hidden = o.disabled; }
    for (const f of fields) if ((f.disabled || (f.tagName === 'SELECT' && f.selectedOptions[0]?.disabled)) && f.value) setField(f, f.dataset.filter === 'orden' ? 'editorial' : '');
    return changed;
  }
  let lastQuery = null, lastNormalized = [''];
  // Texto sin signos: se calcula solo si la búsqueda lo necesita.
  const compactOf = card => card.compact ?? (card.compact = searchOf(card).replace(/[^\p{L}\p{N}]+/gu, ''));
  const queryOf = v => { const q = v.q || ''; if (q !== lastQuery) { lastQuery = q; lastNormalized = searchQuery(q).split(' ').map(term => [term, compact(term)]); } return lastNormalized; };
  const boundsOf = card => { const m = memoFor(card); if (m.lower == null) { const b = catalogueRules.bounds(card.dataset); m.lower = b.lower; m.upper = b.upper; } return m; };
  const lowerOf = card => boundsOf(card).lower;
  const rangeOf = card => { const pages = Number(card.dataset.pages); return !pages ? '' : pages < 200 ? 'breve' : pages < 400 ? 'media' : pages < 600 ? 'larga' : 'muy-larga'; };

  // Sin texto buscado casan todas: antes se normalizaba el texto de las 26.000 tarjetas para comparar con '' (~1 s en
  // móvil con CPU 4x en el primer toque de una pestaña, 23/12).
  const hasTerm = (card, term, flat) => { const rows = flat ? rowsWith(flat) : null; return rows ? rows[card.order] === 1 : searchOf(card).includes(term) || Boolean(flat && compactOf(card).includes(flat)); };
  const textMatch = (card, v) => !v.q || queryOf(v).every(([term, flat]) => hasTerm(card, term, flat) || (v.q === fuzzyQuery && fuzzyTerm(card, term)));
  // Sin portada real (portada provisional) no sale en el listado salvo al buscar por texto: la ficha sigue y vuelve sola al llegar la portada.
  const baseMatch = (card, v) => catalogueRules.coverOk(card.dataset, v) && (!(v.sin || v.solo) || catalogueRules.picksOk(card.dataset, v, cardRoutes(card))) && textMatch(card, v) && estadoOk(card, v) && (!v.paginas || v.paginas === rangeOf(card)) && (!v.desde || (boundsOf(card).upper && boundsOf(card).upper >= v.desde)) && (!v.hasta || (lowerOf(card) && lowerOf(card) <= v.hasta)) && ratingOk(card, v) && priceOk(card, v) && (!v.descuento || matchingOffers(card, v).length > 0);
  // Rutas de Amazon: un libro casa si alguna de sus rutas cumple a la vez todo lo marcado en tipo, género, subgénero y
  // grupo. Así las opciones dependen unas de otras en los dos sentidos (Cocina → sus géneros; Acampada → sus tipos).
  const cardRoutes = card => { const m = memoFor(card); return m.routes || (m.routes = catalogueRules.routesOf(card.dataset, routeTable)); };
  const routesMatch = (card, v) => catalogueRules.routesMatch(cardRoutes(card), v, ROUTE_FACETS);
  const facetMatch = (card, v, k) => {
    const chosen = pick(v[k]);
    if (!chosen.length) return true;
    if (ROUTE_FACETS.includes(k)) return routesMatch(card, v);
    if (k === 'grupo') return chosen.some(x => cardGroups(card).includes(x));
    if (k === 'formato') { const formats = cardFormats(card); return chosen.some(x => formats.has(x)); }
    const cats = cardCategories(card); return chosen.some(x => cats.includes(x));
  };
  function facetValues(card, k) {
    if (k === 'formato') return cardFormats(card);
    if (ROUTE_FACETS.includes(k)) { const m = memoFor(card), key = 'route_' + k; return m[key] || (m[key] = new Set(cardRoutes(card).flatMap(r => r[k]))); }
    const m = memoFor(card), key = k === 'grupo' ? 'groupSet' : 'catSet';
    return m[key] || (m[key] = new Set(k === 'grupo' ? cardGroups(card) : cardCategories(card)));
  }
  let dateLimits = {low: '', high: ''}, syncDates = () => {};
  // <motor-filtros> Un toque en un filtro recorría los 44.000 libros haciendo para cada uno listas y conjuntos nuevos (29/12):
  // ~1,1 s de recuentos en PC y ~5 s en móvil. Aquí se calcula UNA vez lo que no cambia de un libro a otro (qué rutas de
  // Amazon cumplen lo marcado) o de un toque a otro (texto, estado, fechas y precio; qué opciones existen; el orden).
  // La paridad con la cuenta libro a libro la comprueba tests/test-motor-filtros.mjs.
  // Lo que invalida lo guardado: la lista de libros, el mercado, el día y la llegada del resto del índice.
  const dataKey = () => cardsEpoch + '|' + marketEpoch + '|' + today() + '|' + (restCols ? 'vista' : 'entero');
  const remember = (memo, key, make, size) => { let value = memo.get(key); if (value === undefined) { value = make(); if (memo.size >= size) memo.delete(memo.keys().next().value); } else memo.delete(key); memo.set(key, value); return value; };
  const baseMemo = new Map(), orderMemo = new Map();
  let totalsMemo = null;
  // Lo que no son casillas (texto, estado, páginas, fechas, precio, nota): 1 no cumple, 2 cumple, 0 sin mirar todavía.
  const baseOf = v => {
    const only = {...v, orden: ''}, byFormat = v.descuento || v.precio_min || v.precio_max;
    for (const k of FACETS) if (k !== 'formato' || !byFormat) only[k] = '';
    const known = remember(baseMemo, JSON.stringify(only) + '|' + (v.q && v.q === fuzzyQuery ? 'parecidos' + fuzzyStart : '') + '|' + dataKey(), () => new Uint8Array(cards.length), 12);
    return card => (known[card.order] || (known[card.order] = baseMatch(card, v) ? 2 : 1)) === 2;
  };
  // Cada valor de las rutas tiene un número (sin contar dos veces el mismo valor dentro de una ruta).
  const routeIds = new Map(), routeNames = [];
  let routeVals = [];
  const indexRoutes = () => { routeVals = routeTable.map((r, n) => { r.n = n; return ROUTE_FACETS.map(k => [...new Set(r[k])].map(x => { const key = k + '|' + x; let id = routeIds.get(key); if (id === undefined) { routeIds.set(key, id = routeNames.length); routeNames.push([k, x]); } return id; })); }); };
  indexRoutes();
  // De cada ruta, qué falla con lo marcado (un bit por nivel): 0 cumple entera; un solo bit, solo le falta ese nivel.
  const routeState = v => {
    const chosen = ROUTE_FACETS.map(k => new Set(pick(v[k])));
    const failed = chosen.some(c => c.size) ? Uint8Array.from(routeTable, r => ROUTE_FACETS.reduce((bits, k, i) => bits | (chosen[i].size && !r[k].some(x => chosen[i].has(x)) ? 1 << i : 0), 0)) : null;
    return {failed, fine: card => !failed || cardRoutes(card).some(r => !failed[r.n])};
  };
  // Recuento de las opciones de las rutas: cada libro suma una vez por valor aunque lo tenga en varias rutas.
  const routeTally = ({failed}) => {
    const counts = new Uint32Array(routeNames.length), seen = new Uint32Array(routeNames.length);
    let turn = 0;
    const bump = list => { for (const id of list) if (seen[id] !== turn) { seen[id] = turn; counts[id]++; } };
    return {
      add: card => {
        turn++;
        for (const r of cardRoutes(card)) {
          const bits = failed ? failed[r.n] : 0, lists = routeVals[r.n];
          if (!bits) lists.forEach(bump); else if (!(bits & (bits - 1))) bump(lists[31 - Math.clz32(bits)]);
        }
      },
      into: countsBy => { counts.forEach((n, id) => { if (n) countsBy.get(routeNames[id][0]).set(routeNames[id][1], n); }); return countsBy; },
    };
  };
  // El filtro de `v`, preparado para recorrer con él toda la lista.
  const matcher = v => {
    const plain = FACETS.filter(k => !ROUTE_FACETS.includes(k) && pick(v[k]).length), routes = routeState(v), base = baseOf(v);
    return card => routes.fine(card) && plain.every(k => facetMatch(card, v, k)) && base(card);
  };
  // La primera pasada prepara cada libro (sus rutas, si cumple texto y fechas): eran ~0,1 s seguidos en PC y ~0,5 s en móvil
  // dentro del primer filtrado. Hecha antes a trozos, el filtrado encuentra lo mismo ya guardado (31/12).
  const warmFilter = (v, stale) => inSlices(cards, matcher(v), stale);
  // Ordena `hits`. El orden de toda la lista se guarda, así que filtrar dentro de él ya no ordena nada.
  const inOrder = (hits, v, compare) => {
    const key = [v.orden, v.estado, Boolean(v.valoracion), Boolean(v.saga?.length), dataKey()].join('|');
    if (!orderMemo.has(key) && hits.length * 3 < cards.length) return hits.sort(compare);
    const all = remember(orderMemo, key, () => [...cards].sort(compare), 4), inside = new Uint8Array(cards.length);
    for (const card of hits) inside[card.order] = 1;
    return all.filter(card => inside[card.order]);
  };
  // Las opciones que existen (con cualquier filtro): solo se miran la primera vez que se recorre la lista entera.
  const totalsTally = () => {
    const key = dataKey();
    if (totalsMemo?.key === key) return {add: null, done: () => totalsMemo};
    const plain = FACETS.filter(k => !ROUTE_FACETS.includes(k)), totalsBy = new Map(FACETS.map(k => [k, new Set()])), used = new Uint8Array(routeTable.length);
    let anyRange = false, n = 0;
    return {
      add: card => {
        n++; if (!anyRange && rangeOf(card)) anyRange = true;
        for (const r of cardRoutes(card)) used[r.n] = 1;
        for (const k of plain) { const all = totalsBy.get(k); for (const x of facetValues(card, k)) all.add(x); }
      },
      done: () => {
        used.forEach((on, i) => { if (on) for (const list of routeVals[i]) for (const id of list) totalsBy.get(routeNames[id][0]).add(routeNames[id][1]); });
        const totals = {key, totalsBy, anyRange};
        if (n === cards.length && key === dataKey()) totalsMemo = totals;
        return totals;
      },
    };
  };
  // Recuentos del panel en dos pasos (23/12, primer toque en móvil)
  const facetSources = () => ({pagesField: form.querySelector('select[data-filter="paginas"]'), priceField: form.querySelector('[data-filter="precio_min"]'), dateField: form.querySelector('[data-filter="desde"]')});
  function facetTally(v) {
    const countsBy = new Map(FACETS.map(k => [k, new Map()])), totals = totalsTally();
    const perFormat = !v.precio_formato && Boolean(v.descuento || v.precio_min || v.precio_max), plain = FACETS.filter(k => k !== 'formato' && !ROUTE_FACETS.includes(k)), marked = plain.filter(k => pick(v[k]).length);
    const bump = (k, x) => { const counts = countsBy.get(k); counts.set(x, (counts.get(x) || 0) + 1); };
    const {pagesField, priceField, dateField} = facetSources(), pageCounts = new Map(), priceFmts = priceFormats(v), hasFormat = FACETS.includes('formato');
    // Sin filtro de páginas, precio o fecha, sus límites salen de los libros de la vista (23/12, fila 024): con «||» entraban
    // también los próximos y «Publicado desde» dejaba elegir hasta 2027 con 0 libros.
    const base = baseOf(v), pageBase = v.paginas ? baseOf({...v, paginas: ''}) : base, priceBase = v.precio_min || v.precio_max ? baseOf({...v, precio_min: '', precio_max: ''}) : base, dateBase = v.desde || v.hasta ? baseOf({...v, desde: '', hasta: ''}) : base;
    // Marcar «Sagas» pasa la vista de publicados a todos (los tomos por salir también son de la saga): su número ya los cuenta (31/12).
    const sagaBase = plain.includes('saga') && !pick(v.saga).length && effectiveView(v) === 'publicados' ? baseOf({...v, estado: 'todos'}) : null, counted = sagaBase ? plain.filter(k => k !== 'saga') : plain;
    const routes = routeState(v), routeCounts = routeTally(routes);
    let lowPrice = Infinity, highPrice = -Infinity, lowDate = '', highDate = '';
    const add = card => {
      if (totals.add) totals.add(card);
      let failing = '', failed = 0;
      for (const k of marked) if (!facetMatch(card, v, k)) { failing = k; failed++; }
      if (failed > 1) return;
      // Las de Amazon cuentan juntas: falla la ruta entera y cada opción se cuenta con las demás de su ruta.
      const routeFine = routes.fine(card), formatOk = facetMatch(card, v, 'formato');
      if (!failed && routeFine) {
        if (hasFormat) { if (perFormat) { for (const x of facetValues(card, 'formato')) if (baseMatch(card, {...v, formato: [x]})) bump('formato', x); } else if (base(card)) for (const x of facetValues(card, 'formato')) bump('formato', x); }
        if (formatOk) {
          if (pagesField && pageBase(card)) { const r = rangeOf(card); if (r) pageCounts.set(r, (pageCounts.get(r) || 0) + 1); }
          if (priceField && priceBase(card)) for (const [f, c] of formatPrices(card)) if (!priceFmts.length || priceFmts.includes(f)) { if (c < lowPrice) lowPrice = c; if (c > highPrice) highPrice = c; }
          if (dateField && dateBase(card)) { const b = boundsOf(card); if (b.lower && (!lowDate || b.lower < lowDate)) lowDate = b.lower; if (b.upper && b.upper > highDate) highDate = b.upper; }
        }
      }
      if (sagaBase && !failed && routeFine && formatOk) for (const x of facetValues(card, 'saga')) if (sagaBase(card)) bump('saga', x);
      if (!formatOk || !base(card)) return;
      if (!failed) routeCounts.add(card);
      if (!routeFine) return;
      if (failed) for (const x of facetValues(card, failing)) bump(failing, x);
      else for (const k of counted) for (const x of facetValues(card, k)) bump(k, x);
    };
    return {add, done: () => { const {totalsBy, anyRange} = totals.done(); return {totalsBy, countsBy: routeCounts.into(countsBy), pageCounts, anyRange, lowPrice, highPrice, lowDate, highDate}; }};
  }
  // </motor-filtros>
  // La clave es todo lo que cambia los recuentos: el estado, las tarjetas, el mercado y el día (novedades, próximos).
  let facetCache = null;
  // El orden no cambia ningún recuento: con él en la clave, «Ordenar» volvía a contar los 26.000 libros y repintaba el
  // panel dos veces (~5 s con CPU 4x, 26/12).
  const facetKey = v => JSON.stringify({...v, orden: ''}) + '|' + cardsEpoch + '|' + marketEpoch + '|' + today();
  const tallyAll = (v, key = facetKey(v)) => { if (facetCache?.key !== key) { const t = facetTally(v); for (const card of cards) t.add(card); facetCache = {key, counts: t.done()}; } return facetCache.counts; };
  // Ceder el hilo entre trozos: scheduler.yield donde existe (vuelve antes que otras tareas), si no setTimeout.
  const yieldTask = () => globalThis.scheduler?.yield ? globalThis.scheduler.yield() : new Promise(resolve => setTimeout(resolve, 0));
  // Los recuentos del panel no pasan por delante de las tarjetas (26/12)
  const yieldBehindPaint = () => root.dataset.cataloguePainting ? new Promise(resolve => setTimeout(resolve, 0)) : yieldTask();
  const SLICE_MS = 35;
  // Recorre `list` a trozos de SLICE_MS (el reloj, cada 16: mirarlo en cada libro costaba más que el trabajo); `stale()` cierto entre trozos lo abandona (devuelve false).
  const inSlices = async (list, fn, stale = () => false, yieldNow = yieldTask) => {
    for (let i = 0; i < list.length;) {
      const stop = performance.now() + SLICE_MS;
      do fn(list[i], i); while (++i < list.length && (i % 16 || performance.now() < stop));
      if (i < list.length) { await yieldNow(); if (stale()) return false; }
    }
    return true;
  };
  // Al filtrar habiendo bajado por la lista, la página se quedaba al final: con 5 libros en vez de 500 el documento encoge y
  // el navegador recorta el desplazamiento (David, 24/12). Si la cabecera de los resultados ha quedado por encima, se sube a ella.
  const showResultsTop = () => { const head = root.querySelector('.catalogue-results-head'); if (head && head.getBoundingClientRect().top < 0) head.scrollIntoView({block: 'start', behavior: 'instant'}); };
  // La casilla o el campo que se está usando no se mueve bajo el dedo aunque encima aparezcan o desaparezcan opciones: se mide respecto a
  // cada zona con desplazamiento que la contiene (su lista y el panel) y se corrige ahí.
  const holdInPlace = paint => {
    const label = form.contains(document.activeElement) ? document.activeElement.closest('.catalogue-check, .catalogue-panel-fields') : null, areas = [];
    for (let el = label?.parentElement; el && el !== root; el = el.parentElement) if (/auto|scroll/.test(getComputedStyle(el).overflowY)) areas.push(el);
    const gap = area => label.getBoundingClientRect().top - area.getBoundingClientRect().top, before = areas.map(gap);
    // Listas abiertas por encima de lo que se usa: si al acortarse no queda desplazamiento que lo compense (tableta, panel
    // casi entero a la vista), conservan su alto hasta el siguiente cambio.
    const lists = label ? [...form.querySelectorAll('details[open] > .catalogue-facet__options')].filter(l => !l.contains(label) && l.compareDocumentPosition(label) & Node.DOCUMENT_POSITION_FOLLOWING).map(l => [l, l.offsetHeight]) : [];
    for (const l of form.querySelectorAll('.catalogue-facet__options')) l.style.minHeight = '';
    paint();
    if (!label || label.hidden) return;
    const settle = () => areas.reduce((worst, area, i) => { const move = gap(area) - before[i]; if (Math.abs(move) > 1) area.scrollTop += move; return Math.max(worst, before[i] - gap(area)); }, 0);
    if (settle() > 1) { for (const [l, height] of lists) l.style.minHeight = height + 'px'; settle(); }
  };
  // Lo último pintado en el panel (clave y si ya estaba listo): el mismo estado no se repinta (1.500 casillas, ~0,3 s).
  let shownState = null, filterMoved = false, firstFacets = null, paintedKey = '';
  // Con el índice entero, los recuentos de la pestaña tocada acaban mientras llega el HTML de su página, así que el panel se pinta con ella aunque enseguida se marque otra cosa
  const firstFacetsFor = v => (async () => {
    await paintDone.catch(() => {}); await addRest();
    const t = facetTally(v), key = facetKey(v);
    await inSlices(cards, t.add, () => false, yieldBehindPaint);
    facetCache = {key, counts: t.done()};
    holdInPlace(() => renderFacets(v, facetCache.counts)); paintedKey = key + '|' + ready;
    return key;
  })().finally(() => { firstFacets = null; });
  async function renderFacetsLater(v, job) {
    if (!form) return true;
    // Sin el resto del índice no hay recuentos que enseñar: se pide cuando las tarjetas ya están pintadas (no les quita red).
    let shown = null;
    if (restCols || firstFacets) { shown = await (firstFacets || (firstFacets = firstFacetsFor(v))); if (job !== facetJob) return false; }
    const key = facetKey(v);
    if (shown === key || paintedKey === key + '|' + ready) { if (filterMoved) { filterMoved = false; showResultsTop(); } return true; }
    if (facetCache?.key !== key) {
      const t = facetTally(v);
      if (!await inSlices(cards, t.add, () => job !== facetJob, yieldBehindPaint) || job !== facetJob) return false;
      facetCache = {key, counts: t.done()};
    }
    holdInPlace(() => renderFacets(v, facetCache.counts)); paintedKey = key + '|' + ready;
    if (filterMoved) { filterMoved = false; showResultsTop(); }
    return true;
  }
  function renderFacets(v, counts = null) {
    if (!form) return;
    counts = counts || tallyAll(v);
    const typed = pick(v.grupo).length > 0, viewMode = formatRoutes[''] ? formatMode(v) : '';
    const {totalsBy, countsBy, pageCounts, anyRange, lowPrice, highPrice, lowDate, highDate} = counts, {pagesField, priceField, dateField} = facetSources();
    // Extensiones sin libros con el resto de filtros: no se ofrecen (la elegida se conserva). Sin páginas declaradas no se desactiva ninguna.
    if (pagesField) for (const o of pagesField.options) if (o.value) { const off = anyRange && !pageCounts.get(o.value) && !o.selected; if (o.disabled !== off) o.disabled = off; }
    // Precio y fechas: solo valores con algún libro en los resultados (sin ese filtro); sin datos, sin límite.
    if (priceField) {
      const lo = lowPrice < Infinity ? Math.floor(lowPrice / 100) : 0, hi = highPrice > -Infinity ? Math.ceil(highPrice / 100) : 100000;
      for (const [f, min, max] of [[priceField, lo, hi], [form.querySelector('[data-filter="precio_max"]'), lo, hi]]) if (f) { if (f.min !== String(min)) f.min = min; if (f.max !== String(max)) f.max = max; }
    }
    dateLimits = {low: lowDate, high: highDate}; if (dateField) syncDates();
    for (const k of FACETS) {

      const group = form.querySelector('[data-facet-group="' + k + '"]');
      if (!group) continue;
      const own = boxesOf(k);

      let finder = group.querySelector('[data-facet-search]');
      if (!finder && own.length > FACET_SEARCH_FROM) {
        finder = document.createElement('input'); finder.type = 'search'; finder.className = 'catalogue-facet__search'; finder.dataset.facetSearch = '';
        const name = k === 'idioma' ? 'Idioma' : group.querySelector('summary').firstChild.textContent.trim();
        finder.placeholder = 'Buscar en ' + name.toLocaleLowerCase('es') + '…'; finder.setAttribute('aria-label', 'Buscar opciones de ' + name.toLocaleLowerCase('es'));
        finder.addEventListener('input', () => renderFacets(values()));
        finder.addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); });
        group.querySelector('.catalogue-facet__options').before(finder);
      }
      // Sin nada elegido por encima, cada subgénero dice de qué género es y también se encuentra buscando ese género.
      const loose = (k === 'gen' || k === 'sub') && !ROUTE_KEYS.some(x => x !== k && !(k === 'gen' && x === 'sub') && pick(v[x]).length);
      if (group.hasAttribute('data-facet-context') !== loose) group.toggleAttribute('data-facet-context', loose);
      // Solo el nombre: con el recuento dentro, buscar «3» sacaba toda opción con un 3 en su número de libros (30/12).
      const nameOf = label => [...label.children].filter(el => !el.matches('input, [data-facet-count]')).map(el => el.textContent).join(' ');
      const textIn = label => loose ? nameOf(label) + ' ' + (label.querySelector('[data-context]')?.dataset.context || '') : nameOf(label);
      const query = finder ? normalize(finder.value) : '', queryFlat = finder ? compact(finder.value) : '';
      const totals = totalsBy.get(k), counts = countsBy.get(k);
      for (const box of own) {
        const total = totals.has(box.value);
        const count = counts.get(box.value) || 0, label = labelOf(box);

        // Las opciones sin libros desaparecen en vez de quedarse en gris (David, 22/12): menos scroll.
        const hide = (!total || (!count && k !== 'grupo') || (viewMode && k === modeParts(viewMode)[0] && !isMode(box, viewMode)) || (!count && box.value.startsWith('sin-')) || (typed && k !== 'grupo' && !count) || (query && !normalize(textIn(label)).includes(query) && !(queryFlat && compact(textIn(label)).includes(queryFlat)))) && !box.checked;
        if (label.hidden !== hide) label.hidden = hide;
        const badge = label.querySelector('[data-facet-count]'), text = '(' + fmt(count) + ')';
        if (badge.textContent !== text) badge.textContent = text;
        const off = !count && !box.checked;
        if (box.disabled !== off) box.disabled = off;
        label.classList.toggle('is-empty', off);
        if (label.dataset.count !== String(count)) label.dataset.count = count;
      }
      const chosen = own.filter(b => b.checked).length;

      const list = group.querySelector('.catalogue-facet__options'), labels = own.map(labelOf).filter(label => label.parentElement === list);
      // Orden estable: el de la primera pintura. Reordenar por el recuento vivo o subir la marcada hacía saltar las casillas bajo el cursor.
      labels.forEach((label, i) => { if (label.dataset.order == null) label.dataset.order = i; if (label.dataset.base == null) label.dataset.base = label.dataset.count || 0; });
      // Las vacías sí bajan al final (y quedan desactivadas): la marcada ya no sube, así que no se mueve bajo el cursor.
      const empty = label => label.classList.contains('is-empty') && !label.querySelector('input').checked ? 1 : 0;
      // Géneros por tipo de libro (David, 21/12): subtítulo por tipo y sus géneros debajo. Las vacías bajan al final de su tipo.
      const heads = [...list.querySelectorAll(':scope > [data-section-head]')], sectionOf = new Map(heads.map((h, i) => [h.dataset.sectionHead, i]));
      const section = label => sectionOf.has(label.dataset.section) ? sectionOf.get(label.dataset.section) : heads.length;
      // La clave de orden de cada casilla se calcula una vez: el comparador leía dataset y buscaba su input en cada
      // comparación (~30.000 con los 1.500 subgéneros). Mismo orden: sección, vacías al final, base, orden inicial.
      const fixed = FIXED_ORDER.includes(k), sortKey = new Map(labels.map(label => [label, [section(label), empty(label), fixed ? 0 : Number(label.dataset.base), Number(label.dataset.order)]]));
      const ordered = [...labels].sort((a, b) => { const x = sortKey.get(a), y = sortKey.get(b); return x[0] - y[0] || x[1] - y[1] || y[2] - x[2] || x[3] - y[3]; });
      // Con un tipo marcado la lista ya es solo de sus géneros: los subtítulos sobran salvo que haya más de un tipo a la vista.
      const live = new Set(ordered.filter(label => !label.hidden).map(label => label.dataset.section));
      const sequence = heads.length ? ordered.flatMap((label, i) => label.dataset.section !== ordered[i - 1]?.dataset.section && heads[section(label)] ? [heads[section(label)], label] : [label]) : ordered;
      for (const h of heads) { const off = !live.has(h.dataset.sectionHead) || live.size < 2 || (k === 'tipo' && pick(v.grande).length === 1); if (h.hidden !== off) h.hidden = off; }
      if (sequence.some((node, i) => list.children[i] !== node)) {
        // Mover un nodo en el DOM le quita el foco: con el teclado, marcar una casilla (que sube a «elegidas») dejaba el foco en <body>.
        const focused = list.contains(document.activeElement) ? document.activeElement : null;
        list.prepend(...sequence);
        if (focused && document.activeElement !== focused) focused.focus({preventScroll: true});
      }
      // Las listas de categorías no se pliegan: van enteras con desplazamiento propio (David, 22 y 24/12), sin «Ver todas».
      const shown = ordered.filter(label => !label.hidden), limit = k === 'grupo' || ROUTE_KEYS.includes(k) ? Infinity : heads.length ? (live.size < 2 ? 6 : 3 * live.size) : k === 'genero' ? 6 : 8, expanded = group.dataset.expanded === 'true' || Boolean(query);
      let more = group.querySelector('[data-facet-more]');
      if (shown.length > limit && !more) {
        more = document.createElement('button'); more.type = 'button'; more.className = 'catalogue-facet__more'; more.dataset.facetMore = '';
        more.addEventListener('click', () => { group.dataset.expanded = group.dataset.expanded === 'true' ? 'false' : 'true'; renderFacets(values()); });
        list.after(more);
      }
      if (more) {

        const keep = limit;
        const collapsible = shown.length > keep;
        more.hidden = !collapsible;
        // Con subtítulos se pliega por tipo: los 3 primeros géneros de cada uno, no los 6 primeros del primer tipo.
        const rank = new Map();
        shown.forEach(label => { const s = heads.length ? label.dataset.section : ''; const i = rank.get(s) || 0; rank.set(s, i + 1); label.classList.toggle('is-collapsed', collapsible && !expanded && i >= (heads.length && live.size > 1 ? 3 : keep) && !label.querySelector('input').checked); });
        more.textContent = expanded ? 'Ver menos' : 'Ver todas (' + shown.length + ')';
        more.setAttribute('aria-expanded', String(expanded));
      }
      // Los grupos «fuera de escena» (el antiguo tipo/género y el de los grupos grandes) siguen filtrando, pero no se ven
      const barren = !query && own.every(b => labelOf(b).hidden), offstage = group.hasAttribute('data-facet-offstage');
      if (!barren && !offstage) group.dataset.seen = '';
      group.hidden = offstage || (barren && !('seen' in group.dataset));
      group.classList.toggle('is-empty', barren);
      // La que se abrió sola al marcar en la anterior no se queda abierta sin nada dentro
      if (barren && 'sola' in group.dataset) { group.open = false; delete group.dataset.sola; }
      group.querySelector('[data-facet-selected]').textContent = chosen ? '(' + chosen + (chosen === 1 ? ' elegida)' : ' elegidas)') : barren ? '(sin libros)' : '';
      // Marcar un tipo abre «Género» con solo los suyos
      const parent = pick(v.tipo).length || pick(v.grande).length;
      const wanted = Boolean(chosen || (k === 'gen' && parent) || (k === 'sub' && (pick(v.gen).length || parent)) || (k === 'suscripcion' && pick(v.formato).includes('ebook')));
      if (wanted && !('wanted' in group.dataset)) {
        group.dataset.wanted = group.open ? '' : 'auto'; group.open = true;
      } else if (!wanted && 'wanted' in group.dataset) {
        if (group.dataset.wanted === 'auto' && !group.contains(document.activeElement)) group.open = false;
        delete group.dataset.wanted;
      }
    }
    // La fila de arriba no deja marcar un grupo sin libros con lo demás elegido.
    for (const s of showOnly) { const bs = groupBoxes(s); if (!bs.length) continue; const off = bs.every(b => b.disabled && !b.checked); if (ready && s.disabled !== off) s.disabled = off; s.closest('label')?.classList.toggle('is-empty', off); }
    renderCascade();
    fitGrandRow();
  }
  let sagaView = false;
  let typing = 0, typedPending = false;  // lo tecleado que aún no se ha filtrado; «Atrás» lo descarta
  const viewField = () => fields.find(f => f.dataset.filter === 'estado');
  let facetJob = 0, restoredHash = null, lastPath = location.pathname, textWait = 0, restWait = false;
  const saveUrl = (v, push) => { const hash = hashOf(v); if (currentPage > 1) hash.set('pagina', String(currentPage)); const next = routeOf(v) + location.search + (hash.size ? '#' + hash : ''); if (push && next !== location.pathname + location.search + location.hash) history.pushState(null, '', next); else history.replaceState(null, '', next); restoredHash = location.hash; lastPath = location.pathname; };
  // «Buscando…» solo si de verdad hay que esperar: con el índice ya bajado son décimas y el texto parpadeaba. Corto a propósito:
  // la frase larga no cabía junto a los botones y la cabecera entera bajaba y volvía a subir.
  const sayWaiting = wait => setTimeout(() => { if (wait === textWait) countLine().textContent = 'Buscando…'; }, 400);
  // Sin «Sagas» se quita también el «Incluir próximamente» que puso ella. Si después se apaga o se cambia a mano, ya no es
  // suyo: quitarlo, volver a ponerlo y desmarcar «Sagas» lo apagaba igual (QA de #3216, 26/12).
  const sagaLeft = () => { if (sagaView && viewField()?.value !== 'todos') sagaView = false; if (sagaView && !boxesOf('saga').some(b => b.checked)) { sagaView = false; viewField().value = ''; } };
  function apply(save = true) {
    sagaLeft();
    const v = values(), wait = ++textWait;
    if (save && root.querySelector('[data-filter="sin"]')) try { if (v.sin) localStorage.setItem(HIDDEN_KEY, v.sin); else localStorage.removeItem(HIDDEN_KEY); } catch {   }
    syncHidden(v);
    // Llegando la versión nueva: lo marcado queda en la dirección y se filtra con ella (resync llama a apply al acabar).
    if (syncing) { if (save) saveUrl(v, pushNext); paintJob++; facetJob++; setBusy('version', true); syncShowOnly(); previewCascade(v); return; }
    if (v.q && textsMissing) {
      const push = pushNext;
      sayWaiting(wait); root.dataset.facetsPending = 'true'; void previewSearch(v);
      warmSearch().then(ok => { if (wait !== textWait) return; if (ok === false) { if (!syncing) delete root.dataset.facetsPending; return; } pushNext = push; apply(save); pushNext = false; });
      return;
    }
    // Un filtro o un orden que necesita el resto del índice espera a él con el mismo aviso que al cargar el índice: sin
    // él los recuentos y la lista saldrían de datos a medias.
    if (restCols && needsRest(v)) {
      // La dirección (y el paso del historial) se guarda ya, como sin esperar: «Atrás» durante la espera vuelve a donde volvía.
      if (save) saveUrl(v, pushNext);
      // Con la lista del primer toque ya puesta no hay nada que esperar: ni «Buscando…» ni atenuarla otra vez.
      const done = tapLive ? tapKey(v) === tapBase && v[tapFacet].join() === tapShown : !tapSaved && currentPage === 1 && !listPending(v);
      if (!done) sayWaiting(wait);
      restWait = true; paintJob++; facetJob++; root.dataset.facetsPending = 'true'; setBusy('resto', !done); setBusy('tarjetas', false); syncShowOnly(); previewCascade(v);
      addRest().then(() => warmFilter(v, () => wait !== textWait)).then(() => { if (wait !== textWait) return; restWait = false; apply(save); setBusy('resto', false); markReady(); }, () => {
        if (wait !== textWait || syncing) return; textWait++; restWait = false; setBusy('resto', false); delete root.dataset.cataloguePainting; delete root.dataset.facetsPending; markReady();
        countLine().textContent = 'No se pudo preparar la búsqueda completa. Vuelve a intentarlo.';
      });
      return;
    }
    tapLive = false; searchJob++; delete root.dataset.cataloguePreview;
    if (restWait) { restWait = false; setBusy('resto', false); queueMicrotask(() => markReady()); }
    syncShowOnly(); previewCascade(v);
    const nullable = (x, y, desc = false) => x == null ? (y == null ? 0 : 1) : y == null ? -1 : desc ? y - x : x - y;
    const authorDate = card => { const m = memoFor(card), now = today(), key = (v.estado === 'proximos' ? 'p' : 'r') + now; if (m.adKey !== key) { const d = cardDates(card), pick = v.estado === 'proximos' ? d.find(x => x > now) : d.filter(x => x <= now).pop(); m.adKey = key; m.ad = pick ? Date.parse(pick) : null; } return m.ad; };
    const dateOf = card => { if (card.dataset.dates !== undefined) return authorDate(card); const m = memoFor(card); if (m.date === undefined) m.date = card.dataset.published || card.dataset.publishedMonth || card.dataset.year ? Date.parse(card.dataset.published || (card.dataset.publishedMonth ? card.dataset.publishedMonth + '-01' : card.dataset.year + '-01-01')) : null; return m.date; };
    const rating = card => ratingFor(card.dataset.bookId)?.puntuacion ?? null;
    const compare = (a, b) => {


      if (a.dataset.cierre !== undefined && (v.orden === 'editorial' || v.orden === 'premio_desc')) return (v.orden === 'premio_desc' ? nullable(Number(a.dataset.premio) || null, Number(b.dataset.premio) || null, true) : 0) || catalogueRules.byDeadline(a.dataset, b.dataset, today());
      if (v.orden === 'editorial' && v.estado === 'novedades') return freshDate(b).localeCompare(freshDate(a)) || nullable(dateOf(a), dateOf(b), true);
      if (v.orden === 'editorial' && v.valoracion) return nullable(rating(a), rating(b)) || nullable(dateOf(a), dateOf(b), true);
      // «Sagas» marcada: cada saga junta y sus libros en orden de lectura.
      if (v.orden === 'editorial' && v.saga?.length) { const s = c => c.dataset.saga || '\uffff'; return s(a).localeCompare(s(b), 'es') || nullable(dateOf(a), dateOf(b)); }
      if (v.orden === 'editorial' && v.estado === 'proximos') return nullable(dateOf(a), dateOf(b));
      // Reparto, dirección y música: por defecto, quien más películas y series tiene.
      if (v.orden === 'editorial' && root.dataset.catalogueOrden === 'score') return (Number(b.dataset.score) || 0) - (Number(a.dataset.score) || 0) || nullable(dateOf(a), dateOf(b), true);
      switch (v.orden) {
        case 'editorial': case 'fecha_desc': case 'fecha_asc': return nullable(dateOf(a), dateOf(b), v.orden !== 'fecha_asc');
        case 'paginas_asc': case 'paginas_desc': return nullable(Number(a.dataset.pages) || null, Number(b.dataset.pages) || null, v.orden === 'paginas_desc');
        case 'precio_tapa-dura': case 'precio_tapa-blanda': case 'precio_ebook': case 'precio_audiolibro': { const format = [v.orden.slice(7)]; return nullable(priceOf(a, format), priceOf(b, format)); }

        case 'ventas': return nullable(rankFor(a.dataset.bookId), rankFor(b.dataset.bookId)) || nullable(dateOf(a), dateOf(b), true);
        case 'nombre': return (a.dataset.sortName || a.dataset.title || '').localeCompare(b.dataset.sortName || b.dataset.title || '', 'es', {sensitivity: 'base'});
        case 'libros_desc': return nullable(Number(a.dataset.books) || null, Number(b.dataset.books) || null, true) || nullable(dateOf(a), dateOf(b), true);
        case 'destacados': return (Number(b.dataset.score) || 0) - (Number(a.dataset.score) || 0) || nullable(dateOf(a), dateOf(b), true);
        case 'nacimiento_asc': case 'nacimiento_desc': return nullable(Number(a.dataset.born) || null, Number(b.dataset.born) || null, v.orden === 'nacimiento_desc');
        case 'valoracion_desc': return byRating(a.dataset.bookId, b.dataset.bookId) || nullable(dateOf(a), dateOf(b), true);
        default: return 0;
      }
    };

    fuzzyQuery = null;
    let hits = cards.filter(matcher(v));
    const similar = ok => {
      fuzzyQuery = v.q;
      for (fuzzyStart of [false, true]) { const near = cards.filter(matcher(v)); if (ok(near)) return near; }
      return fuzzyQuery = null;
    };
    const fuzzyWorth = v.q && queryOf(v).some(([term]) => term.length >= 4);
    if (fuzzyWorth && !hits.length) hits = similar(near => near.length) || hits;
    else if (fuzzyWorth && queryOf(v).some(([term]) => /\p{L}/u.test(term)) && !hits.some(card => relevance(card, queryOf(v)) > 0)) {
      // Lo exacto solo casa pegando palabras («alanna» dentro de «…al Anna…»): si las erratas traen una palabra parecida de verdad, mandan ellas.
      hits = similar(near => near.some(card => relevance(card, queryOf(v), [], true) > 0)) || hits;
    }
    // Orden por precio de un formato: solo los libros con precio real en ese formato (no «Prueba gratis» ni sin precio).
    if (catalogueRules.priceSortFormat(v)) hits = hits.filter(card => catalogueRules.pricedForSort(card.dataset, v));
    // Con texto buscado y el orden por defecto, primero lo más pertinente; el orden elegido a mano se respeta.
    const terms = v.q ? queryOf(v) : [], byRelevance = terms.length && (!v.orden || v.orden === sortField?.options[0]?.value);
    const rawWords = byRelevance ? v.q.toLocaleLowerCase('es').split(NO_WORD).filter(Boolean) : [];
    const asked = askedOf(terms), series = byRelevance && isSeries(hits, asked), score = byRelevance ? new Map(hits.map(card => [card, relevance(card, terms, rawWords, fuzzyQuery === v.q, asked, series)])) : null;
    const grid = gridBox(), found = inOrder(hits, v, (a, b) => compare(a, b) || ((a.dataset.noCover !== undefined) - (b.dataset.noCover !== undefined)) || a.order - b.order), visible = found.length;
    if (score) found.sort((a, b) => score.get(b) - score.get(a));
    // Y que el desplegable lo diga: al buscar, el orden por defecto no es «Más recientes».
    const byDefault = sortField?.options[0];
    if (byDefault) { byDefault.dataset.label ??= byDefault.textContent; byDefault.textContent = score ? 'Más relevantes' : byDefault.dataset.label; }

    if (cascade && !restCols && kidsRoute !== shownRoute) renderCascade(false, k => { const t = routeTally(routeState(v)); hits.forEach(t.add); return t.into(new Map(ROUTE_FACETS.map(x => [x, new Map()]))).get(k); });
    const job = ++facetJob;
    root.dataset.facetsPending = 'true';
    requestAnimationFrame(() => setTimeout(() => { if (job === facetJob) renderFacetsLater(values(), job).then(async done => { await paintDone; if (done && job === facetJob) delete root.dataset.facetsPending; }, () => { if (job === facetJob) delete root.dataset.facetsPending; }); }, 0));
    const pages = Math.max(1, Math.ceil(visible / pageSize));

    const held = !save && readingOffers.pending;
    if (!held) currentPage = Math.min(currentPage, pages);
    const shownPage = Math.min(currentPage, pages);
    const page = found.slice((shownPage - 1) * pageSize, shownPage * pageSize);

    const jobs = planCards(page), fills = jobs.filter(Boolean), lead = jobs.slice(0, LEAD).filter(Boolean);
    const swap = () => {
      if (!grid) return;
      const els = page.map(elementOf);
      if (grid.children.length !== els.length || els.some((el, i) => grid.children[i] !== el)) {
        const added = els.filter(el => el.parentNode !== grid);
        grid.replaceChildren(...els);
        for (const el of added) { pruneOffers(el); renderNovelty(el); }
      }
      for (const el of els) if (el.hidden) el.hidden = false;
    };
    // La paginación cambia en el acto: si esperase a las tarjetas, un segundo toque rápido en «Siguiente» volvería a la misma página.
    renderPagination(pages);
    const paint = ++paintJob;
    // La lista de antes se queda, atenuada, hasta que lo primero de la nueva está listo: sin huecos en blanco entre medias.
    if (grid && lead.length) {
      setBusy('tarjetas', true);
      Promise.race([Promise.allSettled(lead), new Promise(done => setTimeout(done, LEAD_WAIT))]).then(() => { if (paint === paintJob) { swap(); setBusy('tarjetas', false); } }).catch(() => setBusy('tarjetas', false));
    } else { swap(); setBusy('tarjetas', false); }
    // `data-catalogue-painting` marca ese hueco (la QA espera a que desaparezca).
    const mode = form && formatRoutes[''] ? formatMode(v) : '';
    const highlight = () => { if (grid) { const els = page.map(elementOf); markHits(els, terms, fuzzyQuery === v.q); if (formatRoutes['']) modeCards(els, mode); if (form) routeTags(page, v); } };
    if (fills.length) { root.dataset.cataloguePainting = 'true'; paintDone = Promise.allSettled(fills).then(() => { if (paint === paintJob) { highlight(); delete root.dataset.cataloguePainting; } }); } else { highlight(); paintDone = Promise.resolve(); delete root.dataset.cataloguePainting; }
    if (form) {
      const refineCount = root.querySelector('[data-catalogue-refine-count]');
      const upcomingLink = root.querySelector('[data-catalogue-upcoming]'); if (upcomingLink) upcomingLink.hidden = v.estado === 'proximos' || v.estado === 'todos' || !!root.querySelector('[data-catalogue-views]');

      for (const a of root.querySelectorAll('[data-catalogue-view]')) {
        const shown = effectiveView(v), view = viewTarget(a, shown), current = !isToggle(a) && view === shown;
        markView(a, shown);
        // Con la ruta delante (como la paginación): un href «#q=…» apunta a un ancla inexistente (Pa11y G1 NoSuchID, 24/12).
        const target = {...v, estado: view === 'publicados' && !v.q ? '' : view, orden: view === 'novedades' && !current ? 'editorial' : v.orden}, hash = hashOf(target), href = hash.size ? (formatRoutes[''] ? routeOf(target) : BASE) + '#' + hash : '#';
        if (a.getAttribute('href') !== href) a.setAttribute('href', href);
      }
      const daily = root.querySelector('[data-catalogue-daily]'); if (daily) daily.hidden = effectiveView(v) !== 'novedades';
      syncMode(v);
      if (refineCount) { const active = fields.filter(f => !['q', 'orden', 'estado'].includes(f.dataset.filter) && fieldValue(f) && !f.disabled).length + boxes.filter(b => b.checked && !isMode(b, mode)).length; refineCount.textContent = active ? '· ' + active + (active === 1 ? ' activo' : ' activos') : ''; }
      countLine().textContent = noun(visible) + (visible && fuzzyQuery && fuzzyQuery === v.q ? ' parecidos (sin coincidencia exacta)' : ''); root.querySelector('[data-catalogue-empty]').hidden = visible !== 0;
      const applyButton = root.querySelector('[data-catalogue-apply]'); if (applyButton) applyButton.textContent = 'Ver ' + noun(visible);
      renderActive(v); renderRelax(v, visible);
      const state = JSON.stringify(v); if (save && ready && shownState !== null && shownState !== state) { filterMoved = true; showResultsTop(); } shownState = state;
      if (save) saveUrl(v, pushNext);
      else if (!held && location.hash === restoredHash) {


        const page = currentPage > 1 ? String(currentPage) : null, path = formatRoutes[''] ? routeOf(v) : location.pathname;
        // Al cambiar de ruta el hash se rehace con el estado: el filtro que pasa a la ruta (#formato=ebook → /kindle/) no se repite y el que daba la ruta anterior (/kindle/) no se pierde.
        const hash = path !== location.pathname ? hashOf(v) : new URLSearchParams(location.hash.slice(1));
        if ((hash.get('pagina') !== page && (hash.has('pagina') || page)) || path !== location.pathname) { if (page) hash.set('pagina', page); else hash.delete('pagina'); history.replaceState(history.state, '', path + location.search + (hash.size ? '#' + hash : '')); restoredHash = location.hash; lastPath = location.pathname; }
      }
    }
  }

  const textOf = el => el.textContent.replace(/\s+/g, ' ').trim();
  const dateText = iso => { const [y, m, d] = iso.split('-'); return d + '/' + m + '/' + y; };
  function activeFilters(v) {
    const out = [];
    for (const f of fields) {
      const k = f.dataset.filter, value = fieldValue(f);
      if (!value || f.disabled || k === 'orden') continue;
      if (k === 'sin' || k === 'solo') {
        const list = value.split('|').filter(Boolean);
        for (const token of list) {
          const rest = list.filter(t => t !== token).join('|');
          out.push({text: pickName(k, token), clear: () => { setField(f, (f.value || '').split('|').filter(t => t !== token).join('|')); }, without: s => ({...s, [k]: rest})});
        }
        continue;
      }

      if (k === 'precio_formato' && !v.precio_min && !v.precio_max) continue;
      const name = textOf(f.closest('label')?.firstChild || f);
      let text;
      if (k === 'descuento') text = 'Solo con descuento';
      else if (k === 'q') text = '«' + value + '»';
      else if (k === 'precio_min') text = 'Desde ' + value.replace('.', ',') + ' €';
      else if (k === 'precio_max') text = 'Hasta ' + value.replace('.', ',') + ' €';
      else if (k === 'precio_formato') { const t = textOf(f.selectedOptions[0]); text = 'Precio en ' + (t === 'Kindle' ? t : t.toLocaleLowerCase('es')); }
      else if (k === 'estado') text = f.selectedOptions[0]?.dataset.chip || (value === 'todos' ? 'Publicados y próximos' : textOf(f.selectedOptions[0]));
      else if (f.type === 'date') text = name + ' ' + dateText(value);
      else if (f.tagName === 'SELECT') text = textOf(f.selectedOptions[0]);
      else text = name + ': ' + value;

      out.push({text, clear: () => { setField(f, ''); }, without: s => ({...s, [k]: ''})});
    }

    // En la vista Kindle o Audiolibros su formato no es un filtro que quitar: se sale con el botón de arriba.
    const mode = formatRoutes[''] ? formatMode(v) : '';
    for (const box of boxes) if (box.checked && !isMode(box, mode)) { const k = box.dataset.facet; out.push({facet: k, text: textOf(box.nextElementSibling), clear: () => { box.checked = false; }, without: s => ({...s, [k]: (s[k] || []).filter(x => x !== box.value)})}); }
    return out;
  }



  function pickName(kind, token) {
    const m = /^([a-z]+)([:@>])([a-z0-9-]+)$/.exec(token), group = g => textOf(boxesOf('grupo').find(b => b.value === g)?.nextElementSibling) || g;
    if (!m) return token === 'saga' ? 'Sin sagas' : 'Sin ' + group(token);
    const name = ROUTE_NAMES[m[2] === '>' ? 'gen' : 'tipo']?.get(m[3]) || m[3];
    return (kind === 'sin' ? 'Sin ' + name + ' en ' : name + ' en ') + group(m[1]);
  }

  let relaxToken = 0;
  function renderRelax(v, visible) {
    const empty = root.querySelector('[data-catalogue-empty]');
    if (!empty) return;
    let holder = empty.querySelector('.catalogue-relax');
    if (!holder) { holder = document.createElement('div'); holder.className = 'catalogue-relax'; const title = empty.querySelector('h2'); if (title) title.after(holder); else empty.prepend(holder); }

    if (holder.contains(document.activeElement)) { const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]'); if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); } }
    holder.replaceChildren();
    const token = ++relaxToken;
    holder.hidden = true;
    const active = visible ? [] : activeFilters(v);
    if (!active.length) return;
    const counts = active.map(() => 0), fits = active.map(item => matcher(item.without(v)));

    let at = 0; const batch = Math.max(1, Math.floor(200 / fits.length));
    const step = () => {
      if (token !== relaxToken) return;
      const until = performance.now() + 10;
      while (at < cards.length && performance.now() < until) {
        const end = Math.min(cards.length, at + batch);
        for (; at < end; at++) for (let i = 0; i < fits.length; i++) if (fits[i](cards[at])) counts[i]++;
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

    const count = countLine();
    if (count) { const said = document.createElement('span'); said.className = 'sr-only'; said.textContent = options.length ? '. ' + (options.length === 1 ? 'Hay una opción' : 'Hay ' + options.length + ' opciones') + ' para ampliar la búsqueda' : '. Quitar un solo filtro no es suficiente'; count.append(said); }
    if (!options.length) return;
    const list = document.createElement('ul'); list.className = 'catalogue-relax__list';
    for (const {item, n} of options) {
      const li = document.createElement('li'), button = document.createElement('button');
      button.type = 'button'; button.className = 'catalogue-chip';
      button.textContent = 'Quitar ' + (item.text.startsWith('«') ? item.text : '«' + item.text + '»') + ' · ' + noun(n);
      button.addEventListener('click', () => {
        item.clear(); applyStep();
        const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]');
        if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'nearest'}); }
      });
      li.append(button); list.append(li);
    }
    holder.append(list);
  }
  function renderActive(v) {
    const holder = root.querySelector('[data-catalogue-active]'), link = root.querySelector('[data-catalogue-clear]');
    if (!holder) return;
    // Las categorías de Amazon ya salen como camino en la cascada de arriba: aquí repetían chip (Cómic y manga dos veces).
    const active = activeFilters(v).filter(item => !ROUTE_KEYS.includes(item.facet));
    // Quitar el último chip con el teclado destruía el botón enfocado y el foco caía al <body>: se devuelve al primer chip que quede o al recuento.
    const hadFocus = holder.contains(document.activeElement);
    const restoreFocus = () => { if (!hadFocus) return; const next = holder.querySelector('.catalogue-chip') || root.querySelector('.catalogue-results-head h2, [data-catalogue-count]'); if (next) { next.tabIndex = next.matches('button') ? next.tabIndex : -1; next.focus({preventScroll: true}); } };
    holder.replaceChildren(); holder.hidden = !active.length; if (link) link.hidden = !active.length;
    if (!active.length) { restoreFocus(); return; }
    const list = document.createElement('ul'); list.className = 'catalogue-active__list'; list.setAttribute('aria-label', 'Filtros aplicados');
    for (const item of active) {
      const li = document.createElement('li'), chip = document.createElement('button');
      chip.type = 'button'; chip.className = 'catalogue-chip'; chip.setAttribute('aria-label', 'Quitar el filtro ' + item.text);
      const label = document.createElement('span'); label.textContent = item.text;
      const x = document.createElement('span'); x.setAttribute('aria-hidden', 'true'); x.className = 'catalogue-chip__x'; x.textContent = '×';
      chip.append(label, x);
      chip.addEventListener('click', () => { item.clear(); applyStep(); (root.querySelector('.catalogue-chip') || root.querySelector('.catalogue-results-head h2, [data-catalogue-count]')).focus({preventScroll: true}); });
      li.append(chip); list.append(li);
    }
    const all = document.createElement('button'); all.type = 'button'; all.className = 'catalogue-clear-link'; all.textContent = 'Eliminar todos';
    all.addEventListener('click', clearAll);
    holder.append(list, all); restoreFocus();
  }
  // Eliminar todos quita también el formato: desde Kindle o Audiolibros se vuelve al catálogo entero (casilla = botón).
  function clearAll() {
    for (const f of fields) setField(f, f.dataset.filter === 'orden' ? f.value : '');
    for (const box of boxes) box.checked = false;
    applyStep();
    const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]');
    if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); }
  }
  const pageFromHash = raw => /^\d+$/.test(raw || '') ? Math.max(1, Math.min(100000, Number(raw))) : 1;
  function restore(back) { loadState(back); apply(false); }
  // «back»: al volver atrás se repone todo, también la fecha que tiene el foco (un repaso normal no la pisa mientras se escribe).
  function loadState(back) {
    restoredHash = location.hash;
    const params = new URLSearchParams(location.hash.slice(1));
    currentPage = pageFromHash(params.get('pagina'));
    for (const f of fields) { if (!back && f.type === 'date' && f === document.activeElement) continue; const v = params.get(f.dataset.filter) || (f.dataset.filter === 'orden' ? 'editorial' : ''); setField(f, f.tagName === 'SELECT' && ![...f.options].some(o => o.value === v) ? (f.dataset.filter === 'orden' ? 'editorial' : '') : v); }
    for (const box of boxes) box.checked = params.getAll(box.dataset.facet).includes(box.value);
    // La ruta de la vista (/recomendaciones/kindle/) es su formato: la URL no lo repite en el hash.
    const pathKey = formatRoutes[''] ? modeOfPath(location.pathname) : '', [pathFacet, pathValue] = pathKey.includes(':') ? pathKey.split(':') : ['formato', pathKey];
    if (pathKey && !params.getAll(pathFacet).length) for (const box of boxes) if (box.dataset.facet === pathFacet && box.value === pathValue) box.checked = true;
    lastPath = location.pathname;

    const rawLegacy = params.get('novedad') || '', legacy = /^[0-9]+$/.test(rawLegacy) ? Math.min(Number(rawLegacy), 36500) : 0, since = form?.querySelector('[data-filter="desde"]');

    if (legacy > 0 && since && !since.value) { const [y, m, d] = madridDate.format(new Date()).split('-').map(Number); since.value = new Date(Date.UTC(y, m - 1, d - legacy)).toISOString().slice(0, 10); }
  }
  // Paginador de la página 1 antes de hidratar (ver su llamada): mismas clases que el estático, páginas de la vista
  // que se ve (recuento pregenerado / tamaño de página) y enlaces #pagina=N en la ruta actual.
  function renderPrePager() {
    const grid = gridBox(), total = Number((countLine()?.textContent || '').replace(/\D/g, ''));
    const pages = Math.ceil(total / pageSize);
    if (!grid || !(pages > 1) || root.querySelector('[data-catalogue-pagination]') || Number(staticNav?.dataset.cataloguePageCount) === pages) return null;
    const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
    const link = (text, page, cls) => { const a = el('a', cls, text); const hash = tapShown ? hashOf(values()) : new URLSearchParams(); hash.set('pagina', String(page)); a.href = location.pathname + '#' + hash; return a; };
    const nav = el('nav', 'catalogue-pagination'); nav.dataset.cataloguePagination = ''; nav.setAttribute('aria-label', 'Páginas del catálogo');
    const prev = el('span', 'catalogue-pagination__step', '← Anterior'); prev.setAttribute('aria-disabled', 'true');
    const numbers = el('span', 'catalogue-pagination__pages'), current = el('span', '', '1'); current.setAttribute('aria-current', 'page');
    numbers.append(current);
    // Ventana de la página 1 (pager_window en el generador): 1 2 … N.
    for (const page of pages > 3 ? [2, 0, pages] : pages === 3 ? [2, 3] : [2]) {
      if (!page) { const gap = el('span', 'catalogue-pagination__gap', '…'); gap.setAttribute('aria-hidden', 'true'); numbers.append(gap); continue; }
      const a = link(String(page), page); a.setAttribute('aria-label', 'Página ' + page); numbers.append(a);
    }
    nav.append(prev, numbers, link('Siguiente →', 2, 'catalogue-pagination__step'), el('span', 'catalogue-pagination__position sr-only', 'Página 1 de ' + pages));
    // Como el paginador estático (goPage): tras pulsar, el título del listado sube a la vista.
    nav.addEventListener('click', event => {
      if (hydrated || !event.target.closest?.('a[href]') || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      // Con un filtro recién pintado, la página pedida se aplica al llegar el índice.
      if (tapShown) { event.preventDefault(); tapWait(); tapPage = Number(new URLSearchParams(event.target.closest('a').hash.slice(1)).get('pagina')) || 1; }
      const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]');
      if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'start'}); }
    });
    if (staticNav) staticNav.hidden = true;
    grid.after(nav);
    return nav;
  }

  function renderPagination(pages) {
    if (!form) return;

    const at = Math.min(currentPage, pages);
    let nav = root.querySelector('[data-catalogue-pagination]');
    if (!nav) {
      nav = document.createElement('nav'); nav.className = 'catalogue-pagination';
      nav.dataset.cataloguePagination = ''; nav.setAttribute('aria-label', 'Páginas del catálogo');
      gridBox().after(nav);
    }
    nav.replaceChildren(); nav.hidden = pages <= 1;
    const move = (label, page, disabled) => {
      const button = document.createElement(disabled ? 'span' : 'a');
      button.textContent = label;
      if (/Anterior|Siguiente/.test(label)) button.className = 'catalogue-pagination__step';
      if (disabled) button.setAttribute('aria-disabled', 'true');
      else { const v = values(), hash = hashOf(v); if (page > 1) hash.set('pagina', String(page)); button.href = (formatRoutes[''] ? routeOf(v) : BASE) + (hash.size ? '#' + hash : ''); }
      button.addEventListener('click', event => {
        if (disabled || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        currentPage = page; editing = null; pushNext = true; apply(); pushNext = false;
        const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]');
        heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'start'});
      });
      return button;
    };

    const numbers = document.createElement('span'); numbers.className = 'catalogue-pagination__pages';
    let last = 0;
    for (let page = 1; page <= pages; page++) {
      if (page !== 1 && page !== pages && Math.abs(page - at) > 1) continue;
      if (page - last > 1) { const gap = document.createElement('span'); gap.className = 'catalogue-pagination__gap'; gap.setAttribute('aria-hidden', 'true'); gap.textContent = '…'; numbers.append(gap); }
      const number = move(String(page), page, false); number.setAttribute('aria-label', 'Página ' + page);
      if (page === at) number.setAttribute('aria-current', 'page');
      numbers.append(number); last = page;
    }
    const position = document.createElement('span'); position.className = 'catalogue-pagination__position sr-only'; position.textContent = 'Página ' + at + ' de ' + pages;
    // Caja «Ir a la página»: con cientos de páginas no se imprimen todos los números.
    const jump = document.createElement('form'); jump.className = 'catalogue-pagination__jump';
    const label = document.createElement('label'); label.textContent = 'Ir a la página ';
    const input = document.createElement('input'); Object.assign(input, {type: 'number', min: 1, max: pages, value: at, required: true});
    input.inputMode = 'numeric'; label.append(input);
    const go = document.createElement('button'); go.type = 'submit'; go.textContent = '→'; go.setAttribute('aria-label', 'Ir a la página indicada');
    jump.append(label, ' de ' + pages + ' ', go);
    jump.addEventListener('submit', event => {
      event.preventDefault();
      const raw = input.value.trim();
      currentPage = /^\d+$/.test(raw) ? Math.max(1, Math.min(pages, Number(raw))) : currentPage; editing = null; pushNext = true; apply(); pushNext = false;
      const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]');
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
    let criteria = {}, index = 0, history = [], started = false, done = false;
    const optionsFrom = name => FACETS.includes(name) ? boxes.filter(b => b.dataset.facet === name && !b.value.startsWith('sin-')).map(b => ({label: b.nextElementSibling.textContent, values: {[name]: b.value}})) : [...(fields.find(f => f.dataset.filter === name)?.options || [])].filter(o => o.value && !o.disabled).map(o => ({label: o.textContent, values: {[name]: o.value}}));
    const steps = [
      {key: 'grupo', question: '¿Qué tipo de libro buscas?', options: () => optionsFrom('grupo')},
      {key: 'novedad', question: '¿Buscas algo recién publicado?', options: () => [
        {label: 'Sí, de los últimos 30 días', values: {desde: daysAgo(30)}},
        {label: 'Un próximo lanzamiento', values: {estado: 'proximos'}}]},
      {key: 'genero', question: '¿Qué género te apetece?', options: () => optionsFrom('genero')},
      {key: 'edad', question: '¿Para quién buscas el libro?', options: () => optionsFrom('edad')},
      {key: 'epoca', question: '¿De qué época?', options: () => optionsFrom('epoca')},
      {key: 'paginas', question: '¿Cuánto te apetece leer?', options: () => optionsFrom('paginas')},
      {key: 'formato', question: '¿Tienes un formato en mente?', options: () => optionsFrom('formato')},

      {key: 'precio_max', question: () => criteria.formato ? '¿Qué presupuesto prefieres en ' + optionsFrom('formato').find(o => o.values.formato === criteria.formato).label.toLocaleLowerCase('es') + '?' : '¿Qué presupuesto prefieres (en cualquier formato)?', options: () => [10, 20, 30].map(price => ({label: 'Hasta ' + price + ' €', values: {precio_max: String(price)}}))}
    ];

    const usable = step => {
      const left = cards.filter(matcher(criteria)).length;
      return step.options().filter(o => { const n = cards.filter(matcher({...criteria, ...o.values})).length; return n > 0 && n < left; });
    };
    const button = (label, action) => {
      const element = document.createElement('button'); element.type = 'button'; element.textContent = label;
      element.addEventListener('click', action); return element;
    };
    const reset = () => { criteria = {}; index = 0; history = []; done = false; render(); };
    const showResults = () => {
      for (const field of fields) setField(field, criteria[field.dataset.filter] || (field.dataset.filter === 'orden' ? 'editorial' : ''));
      for (const box of boxes) box.checked = pick(criteria[box.dataset.facet]).includes(box.value);
      applyStep(); done = true; render();
      const result = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]'); result.tabIndex = -1; result.focus({preventScroll: true}); result.scrollIntoView({block: 'start'});
    };
    function render() {
      panel.replaceChildren();
      const count = cards.filter(matcher(criteria)).length;

      if (count <= 3) index = steps.length;
      while (index < steps.length && !usable(steps[index]).length) index++;
      const status = document.createElement('p'); status.className = 'catalogue-quiz__progress'; status.setAttribute('role', 'status');
      const heading = document.createElement('h2'); heading.tabIndex = -1;
      const choices = document.createElement('div'); choices.className = 'catalogue-quiz__choices';
      if (done) {

        status.textContent = 'Resultados del test aplicados · ' + noun(cards.filter(matcher(values())).length);
        heading.textContent = 'Estos son tus ' + NOUN[1];
        choices.append(button('Restablecer filtros', () => { form.reset(); reset(); }));
      } else if (index < steps.length) {
        const question = steps[index].question;
        heading.textContent = typeof question === 'function' ? question() : question;
        for (const option of [...usable(steps[index]), {label: 'Me da igual, continuar', values: {}}]) {
          choices.append(button(option.label, () => {
            history.push({index, criteria: {...criteria}}); criteria = {...criteria, ...option.values}; index++; render();
          }));
        }
      } else {
        status.textContent = noun(count) + (count === 1 ? ' encaja con tus respuestas' : ' encajan con tus respuestas');
        heading.textContent = count ? 'Tu próxima lectura te espera' : 'Los datos han cambiado. Prueba otra selección';
        if (count) choices.append(button('Ver mis resultados', showResults));
      }
      const actions = document.createElement('div'); actions.className = 'catalogue-filter-actions';

      if (!done && index < steps.length) { const now = button('Mostrar ya los resultados (' + noun(count) + ')', showResults); now.className = 'catalogue-quiz__now'; actions.append(now); }
      if (history.length) actions.append(button('← Volver', () => { const previous = history.pop(); done = false; index = previous.index; criteria = previous.criteria; render(); }));
      actions.append(button('Empezar de nuevo', reset));
      status.hidden = !status.textContent;
      panel.append(status, heading, choices, actions); heading.focus({preventScroll: true});
    }
    quiz.addEventListener('toggle', () => { if (quiz.open && !started) { started = true; render(); } });
  }
  // Casillas que mueven otra cosa, antes de que se aplique el filtro
  const onBox = b => {
    const facet = b.dataset.facet, view = viewField();
    if (facet === 'saga' && b.checked && view && effectiveView(values()) === 'publicados') { view.value = 'todos'; sagaView = true; }
    if (facet === 'edicion' && b.checked) for (const other of boxesOf('edicion')) if (other !== b && (b.value === 'edicion-especial' || other.value === 'edicion-especial')) other.checked = false;
  };
  root.addEventListener('change', event => { if (event.target.matches?.('input[data-facet]')) { onBox(event.target); if (!hydrated) { touched = true; previewState(); } } }, true);
  const enableControls = on => {
    if (!form) return;
    form.querySelector('fieldset').disabled = !on; form.querySelector('[type="reset"]').disabled = !on;
    for (const select of root.querySelectorAll('[data-filter="orden"], [data-filter="estado"]')) select.disabled = !on;
    // El buscador está fuera del fieldset (form="…"): se habilita y deshabilita aparte.
    for (const search of fields) if (search.dataset.filter === 'q') search.disabled = !on;
    for (const s of showOnly) { const bs = groupBoxes(s); s.disabled = !on || Boolean(bs.length && bs.every(b => b.disabled) && !s.checked); }
    for (const c of root.querySelectorAll('input[data-ocultar], button[data-elegir]')) c.disabled = !on;
    const viewsNav = root.querySelector('[data-catalogue-views]'); if (viewsNav) viewsNav.toggleAttribute('data-ready', on);
  };
  // Lista = lo pedido en la dirección ya está en la página. Con un filtro que espera al resto del índice se anunciaba antes,
  // con el catálogo aún sin filtrar (QA de main en rojo, 26/12).
  let hydrated = !continuation.length, ready = false, payload = null, touched = false, mounting = null;

  const adoptMarket = () => {
    if (!payload) return;
    marketAdopted++;
    const ids = new Set(cards.map(card => card.dataset.bookId)), known = x => x && typeof x === 'object' && ids.has(x.libro_id);
    market = { offers: payload.offers.filter(known), ratings: payload.ratings.filter(known), sales_ranks: (Array.isArray(payload.sales_ranks) ? payload.sales_ranks : []).filter(known) };
  };

  const warmMarket = () => inSlices(market.offers, o => once(o, offerShape)).then(() => inSlices(market.ratings, r => once(r, ratingShape)));
  const markReady = () => { if (ready && !restWait && !readingOffers.pending) paintDone.then(() => { root.dataset.catalogueReady = 'true'; }, () => { root.dataset.catalogueReady = 'true'; }); };
  // Lo que vale del mercado solo cambia al adoptarlo o cuando vence (o empieza) una entrada: hasta entonces no se revisa.
  let marketUntil = 0, marketOf = -1;
  const marketDue = () => {
    const now = Date.now(); if (marketOf === marketAdopted && now < marketUntil) return false;
    marketOf = marketAdopted; marketUntil = Infinity;
    for (const list of Object.values(market)) for (const x of list) for (const t of [stamp(x.actualizado_en), stamp(x.caduca_en)]) if (t > now && t < marketUntil) marketUntil = t;
    return true;
  };
  const refresh = () => { pruneOffers(); renderNovelty(); if (marketDue() && renderMarket() && ready) apply(false); };
  readingOffers.onChange(() => { renderMarket(); if (ready) { apply(false); markReady(); } });
  window.addEventListener('pageshow', refresh); document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); }); setInterval(() => { if (!document.hidden) refresh(); }, 60000);
  // Con el arranque en trozos (ceder) la carga de la página y el estado de ofertas pueden haber llegado antes que estos
  // oyentes: se aplican ahora, como cuando todo el arranque iba en una sola tarea.
  if (document.readyState === 'complete') refresh(); else if (!readingOffers.pending) renderMarket();
  // El mercado (reading-market.json, 260 KB comprimidos y una tarea de ~0,3 s al leerlo con CPU 4x) no lo usa la primera pantalla
  // Si se empieza por el buscador, va tras los textos: lo que estuviera bajando (medio mega) se corta.
  let marketJob = null, marketStop = null, wrote;
  // Con una búsqueda a medias no se reponen los filtros de la dirección, que aún no la tiene: borraba las últimas letras
  // (31/12). Lo escrito se aplica al acabar, ya con estos datos.
  const loadMarket = () => marketJob || (marketJob = Promise.resolve(wrote).then(() => root.dataset.catalogueMarket === 'off' ? null : fetch('/assets/reading-market.json', { cache: 'no-cache', signal: (marketStop = new AbortController()).signal })).then(r => r?.ok ? r.json() : null).then(p => { if (p?.schema_version === 1 && Array.isArray(p.offers) && Array.isArray(p.ratings)) { payload = p; adoptMarket(); return warmMarket().then(() => { renderMarket(); if (ready && !typedPending && !(textsMissing && values().q)) restore(); }); } }).catch(() => {   }));
  const whenIdle = () => globalThis.requestIdleCallback ? requestIdleCallback(loadMarket, { timeout: 2000 }) : setTimeout(loadMarket, 0);
  if (document.readyState === 'complete') whenIdle(); else window.addEventListener('load', whenIdle, { once: true });
  refresh();
  if (document.fonts) document.fonts.load('1em "CatalogueNovelty"').then(faces => { root.classList.add(faces.length ? 'catalogue-fonts-ready' : 'catalogue-fonts-failed'); }).catch(() => root.classList.add('catalogue-fonts-failed'));
  else root.classList.add('catalogue-fonts-failed');
  // Un role=switch se acciona también con Espacio (en un enlace solo responde Intro).
  root.addEventListener('keydown', event => { if (event.key === ' ' && event.target.matches?.('[data-catalogue-toggle], [data-format-view]')) { event.preventDefault(); event.target.click(); } });
  // La vista estática (/recomendaciones/kindle/) queda, antes de hidratar, igual que tras pulsar el botón: menú, CTA y ficha.
  if (form && formatRoutes[''] && !hydrated) {
    const v0 = values(), m0 = formatMode(v0);
    if (m0) {
      syncMode(v0); modeCards(cards.map(card => card.el).filter(Boolean), m0);
      for (const box of boxes) if (box.dataset.facet === modeParts(m0)[0] && !isMode(box, m0) && !box.checked) { const label = box.closest('label'); if (label) label.hidden = true; }
      // Con Kindle elegido, Kindle+ a la vista (David, 01/01); renderFacets hace lo mismo al filtrar.
      const plus = m0 === 'ebook' ? boxesOf('suscripcion')[0]?.closest('details') : null;
      if (plus && !('wanted' in plus.dataset)) { plus.dataset.wanted = plus.open ? '' : 'auto'; plus.open = true; }
    }
  }
  if (!hydrated) {

    enableControls(true);
    // Solo desde los filtros sin tocar: el navegador puede haber repuesto los de una visita anterior.
    const pristine = boxes.every(b => b.checked === b.defaultChecked) && fields.every(f => f.tagName === 'SELECT' ? f.selectedIndex === Math.max(0, [...f.options].findIndex(o => o.defaultSelected)) : f.value === f.defaultValue);
    if (pristine) { startKey = JSON.stringify(values()); startCount = countLine()?.textContent || ''; if (tapSlugs.size) tapBase = tapKey(values()); }
    for (const type of ['pointerover', 'pointerdown', 'focusin']) grandRow?.addEventListener(type, event => { const slug = event.target.closest?.('label')?.querySelector('input')?.value; if (tapBase && !hydrated && slug) tapFile(slug, 'high'); }, {passive: true});
    for (const type of ['pointerover', 'pointerdown', 'focusin']) if (tapFacet === 'suscripcion') boxesOf(tapFacet)[0]?.closest('details')?.addEventListener(type, () => { if (tapBase && !hydrated) for (const slug of tapSlugs) tapFile(slug, 'high'); }, {passive: true});
    // Hasta que llega el índice las pestañas ya reflejan el hash: sin esto «Próximos» seguía marcando «Ya publicados» durante toda la carga y parecía no responder.
    const previewView = () => {
      const p = new URLSearchParams(location.hash.slice(1)), links = [...root.querySelectorAll('[data-catalogue-view]')], asked = p.get('estado') || (p.get('q')?.trim() ? 'todos' : 'publicados');
      const view = ['publicados', 'novedades', 'proximos', 'todos'].includes(asked) ? asked : 'publicados';
      for (const l of links) { markView(l, view); if (isToggle(l)) l.setAttribute('href', '#estado=' + viewTarget(l, view)); }
    };
    previewView(); window.addEventListener('hashchange', previewView);
    // Lo que pide el enlace se marca desde el principio; si ya se ha tocado algo, un enlace solo cambia la vista.
    const earlyState = () => { for (const k of [...routeLists.keys()]) mountRoute(k); const p = new URLSearchParams(location.hash.slice(1)); if (!touched || (tapSaved && !p.has('estado') && !p.has('pagina'))) loadState(); else { const f = viewField(); if (f && p.has('estado')) setField(f, p.get('estado')); } previewState(); };
    if (location.hash.slice(1)) earlyState();
    window.addEventListener('hashchange', earlyState);

    form?.addEventListener('submit', event => { event.preventDefault(); touched = true; });
    root.addEventListener('input', () => { touched = true; }, true);
    root.addEventListener('change', () => { touched = true; }, true);
    root.addEventListener('input', event => { if (event.target.matches?.('[data-filter="q"]') && !hydrated) previewState(); });
    // Orden, precio, fechas… y «Restablecer»: la lista se marca ocupada al cambiarlos, no antes.
    root.addEventListener('change', event => { if (event.target.matches?.('[data-filter]') && !hydrated) previewState(); });
    form?.addEventListener('reset', () => setTimeout(() => { if (!hydrated) { touched = true; previewState(); } }, 0));
    let resume = false;
    try { resume = sessionStorage.getItem('catalogue-hydrate') === '1'; sessionStorage.removeItem('catalogue-hydrate'); } catch {   }
    // Lo pesado de hidratar (leer el índice) espera a que acabe el toque y se pinte su respuesta: con el índice ya en la
    // caché, leerlo entre el pointerdown y el click retrasaba el click y con él el INP del primer toque (23/12).
    let released = Promise.resolve();
    // Paginador antes de hidratar (QA del catálogo, 24/12)
    const preNav = !location.hash.slice(1) && !resume ? renderPrePager() : null;
    const link = navigator.connection;
    if (root.dataset.catalogueIndex && !link?.saveData && !/2g/.test(link?.effectiveType || '')) {
      // Primero lo que se pinta con la primera pulsación, que es poco; después el índice.
      const warm = () => { if (tapBase && !wrote) for (const slug of tapSlugs) tapFile(slug); warmIndex(); };
      const idle = () => (window.requestIdleCallback ? requestIdleCallback(warm, {timeout: 4000}) : setTimeout(warm, 2000));
      if (document.readyState === 'complete') idle(); else window.addEventListener('load', idle, {once: true});
    }
    if (!location.hash.slice(1) && !resume) await new Promise(resolve => {
      // Un lector de pantalla o el control por voz pulsan sin toque, foco ni tecla: vale también el clic o el cambio.
      const events = ['pointerdown', 'focusin', 'keydown', 'click', 'change'], controls = 'input, select, textarea, button, summary, label, [data-catalogue-view]';
      const go = event => {
        if (event.type !== 'hashchange' && !event.target.closest?.(controls)) return;
        if (event.type !== 'hashchange' && event.target.closest('[data-filter="q"]') && (root.dataset.catalogueIndex || HUB)) { wrote = readTexts().catch(() => {}); if (marketJob && !payload) { marketStop?.abort(); marketJob = null; } }

        if (event.target.closest?.('[data-catalogue-jump]')) return;
        // El aviso de carga cambia el recuento y desplaza la fila de pestañas entre pointerdown y click:
        // el click caía en la cabecera y el primer toque en «Próximos» se perdía (19/12). La pestaña se elige ya aquí.
        const tab = event.type === 'pointerdown' && event.button === 0 && !(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) ? event.target.closest?.('a[data-catalogue-view]') : null;
        // El clic de ese mismo toque ya no cuenta: en móvil llega tras el hashchange, con el href del conmutador ya
        // invertido, y lo volvía a apagar («Solo ya publicados» al primer toque, 20/12).
        if (tab && (isToggle(tab) || tab.getAttribute('aria-current') !== 'true')) {
          location.hash = new URL(tab.href, location.href).hash;
          // Marcada ya en este mismo frame: el hashchange llega en otra tarea, tras lo que haya en cola.
          previewView();
          const swallow = e => { if (e.target.closest?.('a[data-catalogue-view]') === tab) e.preventDefault(); };
          root.addEventListener('click', swallow, {capture: true, once: true}); setTimeout(() => root.removeEventListener('click', swallow, true), 1500);
        }
        if (event.type === 'pointerdown') released = new Promise(done => {
          const end = () => { ['pointerup', 'pointercancel'].forEach(type => window.removeEventListener(type, end, true)); clearTimeout(timer); done(); };
          const timer = setTimeout(end, 1000);
          ['pointerup', 'pointercancel'].forEach(type => window.addEventListener(type, end, true));
        });
        events.forEach(type => root.removeEventListener(type, go, true));
        window.removeEventListener('hashchange', go);
        resolve();
      };
      events.forEach(type => root.addEventListener(type, go, true));
      window.addEventListener('hashchange', go);
    });
    // Solo se atenúa si lo pedido es otra lista (previewState lo hace en cada cambio); el primer toque por sí solo, no.
    waitIfPending(values());
    // Con red móvil lenta el índice tarda ~10 s: sin aviso la lista vieja seguía y el filtro parecía no funcionar.
    // Se atenúa y se marca ocupada mientras llega (una precarga en reposo empeoraba el 18/12, con 4 MB; con el índice partido, no).
    const afterPaint = () => new Promise(done => { const timer = setTimeout(done, 100); requestAnimationFrame(() => setTimeout(() => { clearTimeout(timer); done(); }, 0)); });
    // Casillas de Amazon y mercado mientras llega el índice
    mounting = matchMedia('(max-width:900px)').matches ? released.then(afterPaint).then(() => mountRoutes()) : mountRoutes(true);
    loadMarket();
    const hydratedOk = await hydrate(() => released.then(afterPaint));
    clearTimeout(waitTimer);
    if (!hydratedOk) {
      if (!reloadPending) { setBusy('indice', false); if (chipRow) chipRow.hidden = true; }
      // Sin índice, los enlaces #pagina=N no llevan a nada: vuelve el paginador estático (si lo hay).
      if (tapShown && !reloadPending) gridBox().replaceChildren(...tapSaved.els);
      if (preNav || tapSaved) { root.querySelector('[data-catalogue-pagination]')?.remove(); if (staticNav) staticNav.hidden = false; }
      // «Ver resultados» vive en el fieldset: deshabilitado, el lector quedaba atrapado.
      // Si va a recargarse, los controles siguen vivos hasta cerrar el panel.
      if (!reloadPending) { enableControls(false); const open = document.querySelector('[data-catalogue-refine]'); if (open?.open) open.close(); }
      return;
    }

    const pause = () => new Promise(resolve => setTimeout(resolve, 0));
    hydrated = true; window.removeEventListener('hashchange', previewView); window.removeEventListener('hashchange', earlyState); await pause(); indexCards(fullCards); pruneOffers(); await pause(); adoptMarket(); renderNovelty(); await pause(); await warmMarket(); renderMarket(); await pause();
  }
  await (mounting || mountRoutes());
  if (form) {
    enableControls(true);

    const from = form.querySelector('[data-filter="desde"]'), to = form.querySelector('[data-filter="hasta"]');

    const partialDate = f => f.type === 'date' && f.value !== '' && Number(f.value.slice(0, 4)) < 1000;
    const linkDates = (clamp = true) => { if (!from || !to) return; if (clamp && from.value && to.value && to.value < from.value) to.value = from.value; to.min = from.value || dateLimits.low || '1000-01-01'; from.max = to.value || dateLimits.high || '2100-12-31'; from.min = dateLimits.low || '1000-01-01'; to.max = dateLimits.high || '2100-12-31'; };
    syncDates = () => linkDates(false);
    // Texto: la primera pulsación filtra al momento; dentro de una ráfaga (<180 ms entre letras) se espera a que se deje
    // de teclear. Filtrar en cada letra repintaba la rejilla varias veces por palabra.
    let lastTyped = -Infinity, warmWait = false;
    // Escribir en una misma casilla cuenta como un solo paso del historial.
    const typed = f => f.tagName === 'INPUT' && !['date', 'checkbox'].includes(f.type);
    fields.forEach(f => f.addEventListener(f.type === 'date' ? 'change' : 'input', () => {
      if (partialDate(f)) return;
      // Ordenar por el precio de un formato marca ese formato: la lista queda en él, con su vista y su URL.
      if (f.dataset.filter === 'orden' && /^precio_/.test(f.value)) {
        const want = f.value.slice(7);
        if (boxes.some(b => b.dataset.facet === 'formato' && b.value === want)) for (const b of boxes) if (b.dataset.facet === 'formato') b.checked = b.value === want;
      }
      const run = () => {
        typing = 0;
        // Primera búsqueda escrita: espera al texto preparado a trozos (warmSearch) y filtra una vez con lo que haya escrito.
        if (f.dataset.filter === 'q' && f.value && !searchWarmed) { void previewSearch(values()); if (!warmWait) {
            warmWait = true; root.dataset.facetsPending = 'true';
            warmSearch().then(async ok => {
              // Los textos eran de otra versión: se espera a que la página se ponga al día y se busca entonces. Sin esto la
              // lista se filtraba, pero la búsqueda no llegaba a la dirección y al recargar se perdía (30/12).
              if (ok === false && syncing) { await syncing; ok = true; }
              warmWait = false;
              if (ok !== false && typedPending) run(); else delete root.dataset.facetsPending;
            });
          }
          return;
        }
        typedPending = false;
        linkDates(document.activeElement !== f); currentPage = 1; const url = location.href, going = typed(f) && editing === f; pushNext = !going; apply(); pushNext = false;
        // Si no ha dejado paso (un espacio suelto), el siguiente cambio aún tiene que dejarlo.
        editing = going || (typed(f) && location.href !== url) ? f : null;
      };
      clearTimeout(typing); typedPending = true;
      if (f.dataset.filter === 'q' && f.value) {
        const now = performance.now(), burst = now - lastTyped < 180;
        lastTyped = now;
        if (burst) { typing = setTimeout(run, 180); return; }
      }
      run();
    }));
    // «Desde 20 € hasta 15 €» se entiende como de 15 a 20: al salir de la casilla se ponen en orden.
    const prices = ['precio_min', 'precio_max'].map(k => form.querySelector(`[data-filter="${k}"]`));
    prices.forEach(f => f?.addEventListener('change', () => {
      const [low, high] = prices.map(x => x?.value);
      if (!low || !high || Number(low) <= Number(high)) return;
      setField(prices[0], high); setField(prices[1], low); currentPage = 1; apply();
    }));
    [from, to].forEach(f => f?.addEventListener('blur', () => { if (partialDate(f)) return; const before = to?.value; linkDates(); if (to && to.value !== before) { currentPage = 1; apply(); } }));
    boxes.forEach(b => b.addEventListener('change', () => {
      if (b.dataset.facet === 'formato') { const legacy = fields.find(f=>f.dataset.filter === 'precio_formato'); if (legacy) legacy.value = ''; fitMode(); }
      // Marcar solo Kindle en el panel es lo mismo que pulsar «Kindle» arriba: entra en la vista (con su URL).
      applyStep();

      if (b.dataset.facet === 'grupo' && b.checked) for (const group of form.querySelectorAll('[data-facet-group]')) if (group.dataset.facetGroup !== 'grupo') group.open = group.dataset.facetGroup === 'genero' || group.querySelector('input:checked') !== null;
      // Al marcar una opción se despliega el siguiente bloque de filtros.
      if (b.checked && !ROUTE_KEYS.includes(b.dataset.facet)) {
        const sections = [...form.querySelectorAll('details.catalogue-facet')], here = sections.indexOf(b.closest('details.catalogue-facet'));
        const next = here >= 0 ? sections[here + 1] : null;
        if (next && !next.open) { next.open = true; next.dataset.sola = ''; if (matchMedia('(max-width:900px)').matches) setTimeout(() => next.scrollIntoView({block: 'nearest', behavior: 'smooth'}), 50); }
      }
    }));
    root.querySelector('[data-catalogue-clear]')?.addEventListener('click', clearAll);
    // Estado vacío (fila 005, 24/12): la única acción es quitar los filtros; ya no enlaza al cuaderno.
    root.querySelector('[data-catalogue-clear-all]')?.addEventListener('click', clearAll);
    form.addEventListener('submit', event => { event.preventDefault(); applyStep(); });
    // «Restablecer» dentro de una vista la conserva (como «Borrar todo»): el reset nativo vuelve a la casilla de la página estática.
    form.addEventListener('reset', () => { setTimeout(() => { applyStep(); }, 0); });
    window.addEventListener('hashchange', () => { oldFilter(); if (location.hash !== restoredHash) restore(); });
    // Atrás/adelante entre /recomendaciones/ y /recomendaciones/kindle/ con el mismo hash no lanza hashchange.
    // Los pasos de la cascada (pushState con otro hash) tampoco lo lanzan en todos los motores: se compara también el hash.
    window.addEventListener('popstate', () => { clearTimeout(typing); typedPending = false; editing = null; if (location.pathname !== lastPath || location.hash !== restoredHash) restore(true); });

    // Un enlace de filtro dentro de una tarjeta («Relato» → #genero=relato) enseña el principio de sus resultados.
    root.addEventListener('click', event => {
      const a = event.target.closest?.('a[href*="#"]');
      if (a?.hash.includes('=') && a.pathname === location.pathname && !event.defaultPrevented && !event.ctrlKey && !event.metaKey && !event.shiftKey) setTimeout(showResultsTop, 0);
    });

    root.addEventListener('click', event => {
      const a = event.target.closest?.('[data-format-view]');
      if (!a || !formatRoutes[''] || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const f = a.dataset.formatView;
      if (!boxes.some(b => isMode(b, f))) return;
      event.preventDefault();
      const next = nextView(values(), f, a.getAttribute('aria-pressed') === 'true');
      for (const b of boxes) if (['formato', 'pantalla'].includes(b.dataset.facet)) b.checked = next[b.dataset.facet].includes(b.value);
      for (const field of fields) if (/^precio_/.test(field.dataset.filter)) setField(field, next[field.dataset.filter] || '');
      if (sortField && next.orden) sortField.value = next.orden;
      fitMode(); applyStep();
      a.focus({preventScroll: true});
    });

    root.addEventListener('click', event => {
      const a = event.target.closest?.('[data-catalogue-view]'), select = root.querySelector('[data-filter="estado"]');
      if (!a || !select || select.disabled || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const view = viewTarget(a, select.value || (root.querySelector('[data-filter="q"]')?.value.trim() ? 'todos' : 'publicados')), orden = root.querySelector('[data-filter="orden"]');
      event.preventDefault(); if (a.getAttribute('aria-current') === 'true') return;
      select.value = view === 'publicados' && !root.querySelector('[data-filter="q"]')?.value.trim() ? '' : view;
      if (view === 'novedades' && orden) orden.value = 'editorial';
      applyStep();
    });

    let renderedDay = today();
    const refreshDay = () => { const day = today(); if (day === renderedDay) return; renderedDay = day; apply(false); };
    setInterval(refreshDay, 30000); document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshDay(); }); for (const e of ['focus', 'pageshow']) window.addEventListener(e, refreshDay);
    // Lo marcado mientras cargaba el índice vale igual que tras cargar: una casilla de formato entra en su vista.
    // Con texto escrito (o en el enlace) se prepara antes el texto de búsqueda a trozos (warmSearch).
    if (root.querySelector('[data-filter="q"]')?.value.trim() || new URLSearchParams(location.hash.slice(1)).get('q')?.trim()) await warmSearch();
    if (touched) {
      const wanted = tapPage;
      fitMode();
      const asked = values(); if (!syncing && !(restCols && needsRest(asked))) await warmFilter(asked);
      applyStep();
      if (wanted > 1) { currentPage = wanted; pushNext = true; apply(); pushNext = false; }
      // Quien empezó a escribir antes de cargar sigue en el mismo paso.
      editing = fields.find(f => f === document.activeElement && typed(f) && f.value.trim()) || null;
    } else restore();
  }
  setBusy('indice', false);
  setupQuiz();

  const quizBox = root.querySelector('.catalogue-quiz');
  if (quizBox?.open) quizBox.dispatchEvent(new Event('toggle'));
  ready = true; markReady();
  if (hiddenField) {
    const blank = () => ({...Object.fromEntries(fields.map(f => [f.dataset.filter, ''])), orden: 'editorial', ...Object.fromEntries(FACETS.map(k => [k, []]))});
    const full = c => ({...blank(), ...c});
    // Con orden por precio la lista solo enseña lo que tiene ese precio: se cuenta igual.
    const matching = c => { const q = full(c), list = cards.filter(matcher(q)); return catalogueRules.priceSortFormat(q) ? list.filter(card => catalogueRules.pricedForSort(card.dataset, q)) : list; };
    window.catalogueElegir = {
      preparar: () => addRest(),
      libros: matching,
      contar: c => matching(c).length,
      ficha: card => ({grupo: cardGroups(card)[0], rutas: cardRoutes(card)}),
      tiposDeLibro: () => boxesOf('grupo').map(b => b.value),
      nombre: (nivel, valor) => ROUTE_NAMES[nivel]?.get(valor) || valor,
      opciones: name => [...(fields.find(f => f.dataset.filter === name)?.options || [])].filter(o => o.value).map(o => ({label: o.textContent, value: o.value})),
      haceDias: daysAgo,
      actual: values,
      grupos: () => { const n = count(matching({}).map(card => cardGroups(card)[0])); return boxesOf('grupo').map(b => ({id: b.value, n: n.get(b.value) || 0})).filter(g => g.n).sort((a, b) => b.n - a.n); },
      generos: g => { const list = matching({grupo: [g]}); return [...count(list.flatMap(card => facetRoute(card, 'tipo')))].filter(([id, n]) => id !== 'universitarios' && n >= list.length * .01).map(([id, n]) => ({id, n, nombre: ROUTE_NAMES.tipo.get(id) || id})).sort((a, b) => b.n - a.n); },
      aplicar: c => {
        for (const f of fields) if (f.dataset.filter !== 'orden') setField(f, c[f.dataset.filter] || '');
        else if (!c.orden && catalogueRules.priceSortFormat(values())) setField(f, 'editorial');
        for (const box of boxes) box.checked = catalogueRules.pick(c[box.dataset.facet]).includes(box.value);
        touched = true; fitMode(); applyStep();
        const heading = root.querySelector('.catalogue-results-head h2, [data-catalogue-count]');
        if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); heading.scrollIntoView({block: 'start'}); }
      },
    };
    document.dispatchEvent(new Event('catalogue-elegir-lista'));
  }
  // Con el primer resultado ya pintado se traen los textos
  if (textsMissing && HUB) root.querySelector('[data-filter="q"]')?.addEventListener('focus', () => readTexts().catch(() => {}), {once: true});
  else if (textsMissing && !navigator.connection?.saveData) paintDone.then(() => setTimeout(() => addRest().catch(() => {}).then(() => addTexts()).catch(() => {}), 300)).catch(() => {});
})();

// Compartir ficha: hoja nativa del móvil o, sin ella, copia el enlace (delegado). Con data-copiar, siempre copia.
(() => {
  let toast = null, timer = 0;
  const say = text => {
    if (!toast) { toast = document.createElement('div'); toast.className = 'catalogue-toast'; toast.setAttribute('role', 'status'); document.body.append(toast); }
    toast.textContent = text; toast.classList.add('is-on');
    clearTimeout(timer); timer = setTimeout(() => toast.classList.remove('is-on'), 2200);
  };
  document.addEventListener('click', async event => {
    const button = event.target.closest?.('.catalogue-share');
    if (!button) return;
    event.preventDefault(); event.stopPropagation();
    const link = new URL(button.dataset.shareUrl, location.origin);
    if (link.origin !== location.origin) return;
    const data = {title: button.dataset.shareTitle, url: link.href};
    try {
      if (navigator.share && !('copiar' in button.dataset)) { await navigator.share(data); return; }
      await navigator.clipboard.writeText(link.href); say('Enlace copiado');
    } catch (error) {
      if (error?.name === 'AbortError') return;
      say('No se pudo compartir');
    }
  });
})();

// Test y «Ver más» de lo que se quita: su código solo se descarga al pedirlo.
(() => {
  let busy = false, modulo = null;
  const traer = button => {
    const src = button.dataset.src || '';
    if (!/^\/assets\/catalogue-elegir\.mjs\?v=[A-Za-z0-9_.-]+$/.test(src)) return Promise.reject(new Error('Ruta no válida'));
    return modulo || (modulo = import(src).catch(error => { modulo = null; throw error; }));
  };
  // Su código (8 KB) se trae en reposo: pedido al pulsar, quedaba detrás de la carga del índice y la ventana
  // tardaba 10 s en un móvil lento.
  const enReposo = () => { const button = document.querySelector('button[data-elegir]'); if (button && !navigator.connection?.saveData) traer(button).catch(() => {}); };
  const programar = () => (window.requestIdleCallback ? requestIdleCallback(enReposo, {timeout: 3000}) : setTimeout(enReposo, 1500));
  if (document.readyState === 'complete') programar(); else window.addEventListener('load', programar, {once: true});
  document.addEventListener('click', async event => {
    const button = event.target.closest?.('button[data-elegir]');
    if (!button || busy) return;
    busy = true; button.setAttribute('aria-busy', 'true');
    try {
      // La ventana se abre ya; los libros llegan mientras se lee la primera pregunta (11 s en un móvil lento).
      const listo = (async () => {
        if (!window.catalogueElegir) await new Promise((resolve, reject) => { const t = setTimeout(reject, 90000); document.addEventListener('catalogue-elegir-lista', () => { clearTimeout(t); resolve(); }, {once: true}); });
        await window.catalogueElegir.preparar();
      })();
      listo.catch(() => {});
      const module = await traer(button);
      if (button.dataset.elegir === 'test') module.abrirTest(listo); else module.abrirOcultar(listo);
      await listo;
    } catch {
      const line = document.querySelector('[data-reading-catalogue] [data-catalogue-count]');
      if (line) line.textContent = 'No se pudo abrir. Vuelve a intentarlo.';
    } finally { busy = false; button.removeAttribute('aria-busy'); }
  });
})();

// Hoja de categorías («Ver todas»): abre/cierra el diálogo y filtra al escribir.
(() => {
  const norm = t => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  document.addEventListener('click', e => {
    const open = e.target.closest('[data-genres-open]');
    if (open) {
      const sheet = open.closest('.quick-genres')?.querySelector('.genres-sheet');
      if (sheet?.showModal) { sheet.showModal(); open.setAttribute('aria-expanded', 'true'); sheet.querySelector('[data-genres-search]')?.focus(); }
      return;
    }
    const sheet = e.target.closest('.genres-sheet') || (e.target.matches?.('.genres-sheet') ? e.target : null);
    if (e.target.closest('[data-genres-close]')) e.target.closest('.genres-sheet')?.close();
    else if (e.target.matches?.('.genres-sheet')) e.target.close();
    else if (sheet && e.target.closest('a')) sheet.close();
  });
  // Con el teclado virtual abierto solo se encoge el viewport visual: la hoja (anclada abajo) quedaba tapada.
  // Se mide en cada resize/scroll del visualViewport y la hoja sube sobre el teclado y limita su altura al hueco visible.
  const fit = () => {
    const sheet = document.querySelector('.genres-sheet[open]'), vv = window.visualViewport;
    if (!sheet) return;
    const covered = vv ? Math.max(0, Math.round(innerHeight - vv.height - vv.offsetTop)) : 0;
    if (covered > 0) { sheet.style.setProperty('--sheet-lift', covered + 'px'); sheet.style.setProperty('--sheet-room', Math.round(vv.height) + 'px'); }
    else { sheet.style.removeProperty('--sheet-lift'); sheet.style.removeProperty('--sheet-room'); }
    if (covered > 0) { const input = sheet.querySelector('[data-genres-search]'); if (input && document.activeElement === input) input.scrollIntoView({block: 'nearest'}); }
  };
  window.visualViewport?.addEventListener('resize', fit); window.visualViewport?.addEventListener('scroll', fit);
  document.addEventListener('focusin', e => { if (e.target.matches?.('[data-genres-search]')) { fit(); setTimeout(fit, 300); } });
  document.addEventListener('close', e => e.target.matches?.('.genres-sheet') && e.target.parentElement.querySelector('[data-genres-open]')?.setAttribute('aria-expanded', 'false'), true);
  document.addEventListener('input', e => {
    const box = e.target.closest?.('[data-genres-search]');
    if (!box) return;
    const sheet = box.closest('.genres-sheet'), q = norm(box.value);
    let shown = 0;
    sheet.querySelectorAll('.genres-sheet__grid li').forEach(li => {
      const ok = !q || norm(li.querySelector('a')?.dataset.genreName).includes(q);
      li.hidden = !ok; if (ok) shown++;
    });
    sheet.querySelector('.genres-sheet__empty').hidden = shown > 0;
  });
})();
