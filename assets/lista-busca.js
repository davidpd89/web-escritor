// «Busca en esta lista» de los índices (sagas, premios, oficios, categorías): filtra los enlaces que ya están en la página.
(() => {
  const box = document.querySelector('[data-lista-busca]'), main = box?.closest('main');
  if (!main) return;
  const norm = t => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const status = main.querySelector('[data-lista-estado]');
  const blocks = [...main.querySelectorAll('.bk-bloque')].map(el => ({
    el, title: norm(el.querySelector('h2')?.textContent),
    rows: [...el.querySelectorAll('.bk-ranking > li, .bk-motivos > li, .bk-fichas > li')].map(li => ({li, text: norm(li.textContent), key: li.querySelector('a')?.getAttribute('href') || li.textContent})),
    folds: [...el.querySelectorAll('details')].map(d => ({d, open: d.open}))
  }));
  const rest = main.querySelectorAll('.bk-pestanas, .catalogue-related, .bk-preguntas');
  let last = '';
  const apply = () => {
    const q = norm(box.value), words = q.split(/\s+/).filter(Boolean), found = new Set();
    if (q === last) return;
    const starts = !last;
    last = q;
    rest.forEach(el => { el.hidden = !!q; });
    blocks.forEach(b => {
      // Con el nombre del bloque se enseña entero («ficción» → sus categorías); las letras sueltas (A, B…) no cuentan.
      const whole = !!q && b.title.length > 2 && words.every(w => b.title.includes(w));
      let any = whole || !q;
      b.rows.forEach(r => {
        const ok = !q || whole || words.every(w => r.text.includes(w));
        r.li.hidden = !ok;
        if (ok && q) { any = true; found.add(r.key); }
      });
      if (whole && !b.rows.length) found.add(b.title);
      b.el.hidden = !any;
      b.folds.forEach(f => { if (q && starts) f.open = f.d.open; f.d.open = q ? true : f.open; });
    });
    if (status) status.textContent = !q ? '' : found.size ? found.size.toLocaleString('es-ES') + (found.size === 1 ? ' resultado' : ' resultados') : 'No hay resultados. Prueba con otra palabra.';
  };
  box.disabled = false;
  box.addEventListener('input', apply);
  window.addEventListener('pageshow', apply);
  if (box.value) apply();
})();
