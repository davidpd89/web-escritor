/* Atlas literario: filtros, buscador, orden y panel del listado común del catálogo.
   Mejora progresiva: sin JS se ven todas las tarjetas. El marcado del panel es el de los listados del catálogo
   (filter_panel); este código es propio del Atlas (no carga reading-catalogue.js, David 25/12/2026). */
(function () {
  'use strict';
  var root = document.querySelector('.atlas-catalogue');
  if (!root) return;
  var form = root.querySelector('[data-atlas-filters], [data-catalogue-filters]');
  var grid = root.querySelector('.atlas-grid');
  var cards = Array.prototype.slice.call(root.querySelectorAll('[data-atlas-card]'));
  var count = root.querySelector('[data-atlas-count]');
  var empty = root.querySelector('[data-atlas-empty]');
  var moreWrap = root.querySelector('[data-atlas-more-wrap]');
  var more = root.querySelector('[data-atlas-more]');
  var sort = root.querySelector('[data-atlas-sort]');
  var layout = root.querySelector('.catalogue-layout');
  var refine = root.querySelector('[data-catalogue-refine]');
  var toggle = root.querySelector('[data-catalogue-refine-toggle]');
  var toggleCount = root.querySelector('[data-catalogue-refine-count]');
  var applyButton = root.querySelector('[data-catalogue-apply]');
  var PAGE = 24;
  var limit = PAGE;
  var leida = '';
  if (!form || !cards.length) return;
  var fieldset = form.querySelector('fieldset');
  var search = root.querySelector('[data-filter="q"]');
  var reset = form.querySelector('button[type="reset"]');
  var groups = Array.prototype.slice.call(form.querySelectorAll('[data-facet-group]'));
  var KEYS = groups.map(function (g) { return g.getAttribute('data-facet-group'); });
  var original = cards.slice();

  function norm(s) {
    return String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  }
  cards.forEach(function (card) { card._search = norm(card.getAttribute('data-search')); });

  function num(card, key) { return parseInt(card.getAttribute('data-' + key) || '0', 10); }
  function order() {
    if (!sort || !grid) return;
    var how = sort.value;
    var sorted = original.slice();
    if (how === 'az') {
      sorted.sort(function (a, b) { return norm(a.getAttribute('data-title')).localeCompare(norm(b.getAttribute('data-title')), 'es'); });
    } else if (how === 'autores' || how === 'libros' || how === 'lugares') {
      sorted.sort(function (a, b) { return num(b, how) - num(a, how); });
    }
    sorted.forEach(function (card) { grid.appendChild(card); });
    cards = sorted;
  }
  function selected() {
    var out = {};
    KEYS.forEach(function (key) {
      out[key] = Array.prototype.slice.call(form.querySelectorAll('input[data-facet="' + key + '"]:checked'))
        .map(function (i) { return i.value; });
    });
    return out;
  }
  function matches(card, state, query, skip) {
    if (query && card._search.indexOf(query) === -1) return false;
    return KEYS.every(function (key) {
      if (key === skip || !state[key].length) return true;
      var values = (card.getAttribute('data-' + key) || '').split(' ').filter(Boolean);
      return state[key].some(function (v) { return values.indexOf(v) !== -1; });
    });
  }
  // paso: 'push' = una elección (atrás la deshace), 'no' = viene del historial; si falta, se corrige la dirección actual.
  function apply(paso) {
    var state = selected();
    var query = norm(search ? search.value.trim() : '');
    var shown = 0;
    var shownNow = 0;
    cards.forEach(function (card) {
      var ok = matches(card, state, query, null);
      if (ok) shown += 1;
      var visible = ok && shown <= limit;
      card.hidden = !visible;
      if (visible) shownNow += 1;
    });
    if (moreWrap) moreWrap.hidden = shownNow >= shown;
    var chosenTotal = 0;
    groups.forEach(function (group) {
      var key = group.getAttribute('data-facet-group');
      var chosen = state[key].length;
      chosenTotal += chosen;
      var badge = group.querySelector('[data-facet-selected]');
      if (badge) badge.textContent = chosen ? '(' + chosen + ')' : '';
      Array.prototype.slice.call(group.querySelectorAll('input[data-facet]')).forEach(function (input) {
        var n = cards.filter(function (card) {
          if (!matches(card, state, query, key)) return false;
          return (card.getAttribute('data-' + key) || '').split(' ').indexOf(input.value) !== -1;
        }).length;
        var small = input.parentNode.querySelector('[data-facet-count]');
        if (small) small.textContent = '(' + n + ')';
        input.disabled = n === 0 && !input.checked;
      });
    });
    if (toggleCount) toggleCount.textContent = chosenTotal ? '· ' + chosenTotal + (chosenTotal === 1 ? ' activo' : ' activos') : '';
    if (count) {
      var total = shown === 1 ? '1 resultado' : shown + ' resultados';
      // Tras «Mostrar más» el total no cambia: el estado anuncia cuántas se ven ya.
      if (limit > PAGE && shown > PAGE) total += shownNow >= shown ? ' · se muestran todos' : ' · se muestran ' + shownNow;
      count.textContent = total;
    }
    if (applyButton) applyButton.textContent = 'Ver ' + shown + (shown === 1 ? ' ciudad' : ' ciudades');
    if (empty) empty.hidden = shown !== 0;
    var dirty = Boolean(query) || KEYS.some(function (key) { return state[key].length; });
    if (reset) reset.disabled = !dirty;
    if (paso !== 'no') writeUrl(state, search ? search.value.trim() : '', paso);
    leida = location.search;
  }
  function writeUrl(state, q, paso) {
    try {
      var params = new URLSearchParams();
      if (q) params.set('q', q);
      if (sort && sort.value && sort.value !== sort.options[0].value) params.set('orden', sort.value);
      KEYS.forEach(function (key) { state[key].forEach(function (v) { params.append(key, v); }); });
      var qs = params.toString();
      var url = location.pathname + (qs ? '?' + qs : '') + location.hash;
      if (url === location.pathname + location.search + location.hash) return;
      history[paso === 'push' ? 'pushState' : 'replaceState'](null, '', url);
    } catch (e) { /* sin historial: los filtros siguen funcionando */ }
  }
  function readUrl() {
    try {
      var params = new URLSearchParams(location.search);
      if (search) search.value = (params.get('q') || '').slice(0, 200);
      Array.prototype.forEach.call(form.querySelectorAll('input[data-facet]'), function (i) { i.checked = false; });
      if (sort) {
        sort.selectedIndex = 0;
        var wanted = params.get('orden');
        if (Array.prototype.some.call(sort.options, function (o) { return o.value === wanted; })) sort.value = wanted;
      }
      KEYS.forEach(function (key) {
        params.getAll(key).forEach(function (v) {
          var input = form.querySelector('input[data-facet="' + key + '"][value="' + (window.CSS && CSS.escape ? CSS.escape(v) : v) + '"]');
          if (input) { input.checked = true; var d = input.closest('details'); if (d) d.open = true; }
        });
      });
    } catch (e) { /* URL ilegible: se ignora */ }
  }

  // Marcar una casilla o cambiar el orden es un paso del historial; teclear en el buscador, no.
  function filtered(event) {
    var el = event && event.target;
    limit = PAGE;
    apply(el && (el === sort || el === form || el.type === 'checkbox') ? 'push' : '');
  }
  window.addEventListener('popstate', function () {
    if (location.search === leida) return;
    limit = PAGE;
    readUrl();
    order();
    apply('no');
  });
  form.addEventListener('input', filtered);
  form.addEventListener('change', filtered);
  // El buscador del panel común vive fuera del <form> (atributo form=): sus eventos no llegan al formulario.
  if (search && !form.contains(search)) search.addEventListener('input', filtered);
  if (sort) sort.addEventListener('change', function (event) { order(); filtered(event); });
  // Al revelar una tanda, el foco pasa al enlace de la primera entrada nueva.
  function showMore() {
    var before = cards.filter(function (card) { return !card.hidden; });
    limit += PAGE;
    apply();
    var first = cards.filter(function (card) { return !card.hidden && before.indexOf(card) === -1; })[0];
    if (!first) return;
    var target = first.querySelector('h3 a[href]') || first.querySelector('a[href]');
    if (!target) { first.setAttribute('tabindex', '-1'); target = first; }
    target.focus();
  }
  if (more) more.addEventListener('click', showMore);
  form.addEventListener('submit', function (event) { event.preventDefault(); filtered(); if (isOpen()) { closePanel(); showResults(); } });
  form.addEventListener('reset', function (event) {
    window.setTimeout(function () {
      if (search && !form.contains(search)) search.value = '';
      filtered(event);
      // Con la hoja del móvil abierta, el buscador queda detrás: el foco se queda dentro, en «Ver N ciudades».
      if (isOpen()) { if (applyButton) applyButton.focus(); return; }
      var active = document.activeElement;
      if (search && (!active || active === document.body || active === reset)) search.focus();
    }, 0);
  });

  // Panel común: plegar y desplegar en escritorio; en el móvil, la misma hoja modal que el resto de listados.
  var mobile = window.matchMedia('(max-width:900px)');
  var smooth = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth';
  function isOpen() { return Boolean(refine && refine.localName === 'dialog' && refine.open); }
  function openPanel() {
    if (!refine || refine.localName !== 'dialog' || refine.open) return;
    refine.setAttribute('data-open', '');
    refine.showModal();
    if (toggle) toggle.setAttribute('aria-expanded', 'true');
    document.documentElement.setAttribute('data-filtros-abiertos', '');
  }
  function closePanel() { if (isOpen()) refine.close(); }
  function panelClosed() {
    refine.removeAttribute('data-open');
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
    document.documentElement.removeAttribute('data-filtros-abiertos');
  }
  function showResults() {
    var head = root.querySelector('.catalogue-results-head') || grid;
    window.setTimeout(function () { if (head) head.scrollIntoView({ block: 'start', behavior: smooth }); }, 60);
  }
  function fitPanel() {
    if (!refine) return;
    closePanel();
    var tag = mobile.matches ? 'dialog' : 'div';
    if (refine.localName !== tag) {
      var next = document.createElement(tag);
      Array.prototype.forEach.call(refine.attributes, function (attr) {
        if (attr.name !== 'open' && attr.name !== 'data-open') next.setAttribute(attr.name, attr.value);
      });
      while (refine.firstChild) next.appendChild(refine.firstChild);
      refine.replaceWith(next);
      refine = next;
      if (tag === 'dialog') {
        refine.addEventListener('close', panelClosed);
        // Tocar el fondo oscurecido, por encima de la hoja, la cierra.
        refine.addEventListener('click', function (event) {
          if (event.target === refine && event.clientY < refine.getBoundingClientRect().top) closePanel();
        });
      }
    }
    // En el móvil los grupos salen plegados, salvo los que ya tienen algo elegido.
    groups.forEach(function (group) { group.open = !mobile.matches || Boolean(group.querySelector('input:checked')); });
  }
  function openSort() {
    var sheet = document.createElement('dialog');
    var head = document.createElement('div');
    var title = document.createElement('h2');
    var done = document.createElement('button');
    var select = sort.cloneNode(true);
    sheet.className = 'catalogue-sort-sheet';
    sheet.setAttribute('aria-label', 'Ordenar');
    head.className = 'catalogue-sort-sheet__head';
    title.textContent = 'Ordenar';
    done.type = 'button';
    done.textContent = '×';
    done.setAttribute('aria-label', 'Cerrar');
    ['id', 'name', 'form', 'data-atlas-sort', 'data-filter'].forEach(function (name) { select.removeAttribute(name); });
    select.setAttribute('aria-label', 'Ordenar por');
    select.value = sort.value;
    select.addEventListener('change', function () {
      sheet.close();
      sort.value = select.value;
      sort.dispatchEvent(new Event('change', { bubbles: true }));
      showResults();
    });
    done.addEventListener('click', function () { sheet.close(); });
    sheet.addEventListener('close', function () { sheet.remove(); });
    head.appendChild(title);
    head.appendChild(done);
    sheet.appendChild(head);
    sheet.appendChild(select);
    layout.appendChild(sheet);
    sheet.showModal();
  }
  root.addEventListener('click', function (event) {
    var el = event.target.closest('button');
    if (!el || !root.contains(el)) return;
    if (el.hasAttribute('data-catalogue-fold') && layout) {
      layout.classList.add('is-folded');
      el.setAttribute('aria-expanded', 'false');
    } else if (el.hasAttribute('data-catalogue-unfold') && layout) {
      layout.classList.remove('is-folded');
      var key = el.getAttribute('data-catalogue-unfold');
      var group = key && form.querySelector('[data-facet-group="' + key + '"]');
      if (group) { group.open = true; var s = group.querySelector('summary'); if (s) s.focus(); }
    } else if (el.hasAttribute('data-catalogue-refine-toggle')) {
      if (isOpen()) closePanel(); else openPanel();
    } else if (el.hasAttribute('data-catalogue-apply')) {
      closePanel();
      showResults();
    } else if (el.hasAttribute('data-catalogue-mobile-sort') && sort && layout) {
      openSort();
    }
  });

  if (fieldset) fieldset.disabled = false;
  if (search) search.disabled = false;
  Array.prototype.slice.call(root.querySelectorAll('[data-catalogue-mobile-sort], [data-catalogue-refine-toggle]'))
    .forEach(function (b) { b.disabled = false; });
  readUrl();
  order();
  apply();
  fitPanel();
  mobile.addEventListener('change', fitPanel);
})();
