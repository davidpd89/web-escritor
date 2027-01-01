// Portada por caminos: une cada tarjeta con su bloque del menú y recuerda el
// último camino elegido para ofrecer «Seguir por aquí» en la siguiente visita.
(() => {
  const CLAVE = 'dp-camino';
  const tarjetas = document.querySelectorAll('.portal-tile[data-camino]');
  if (!tarjetas.length) return;
  const menu = (key) => document.querySelector(`.masthead-nav--caminos a[data-camino="${key}"]`)?.closest('.masthead-nav__item');
  let guardado = null;
  try { guardado = localStorage.getItem(CLAVE); } catch (_) { /* sin almacenamiento */ }
  tarjetas.forEach((t) => {
    const key = t.dataset.camino;
    if (key === guardado) t.querySelector('.portal-tile__seguir')?.removeAttribute('hidden');
    const marcar = (on) => menu(key)?.classList.toggle('is-camino', on);
    t.addEventListener('mouseenter', () => marcar(true));
    t.addEventListener('mouseleave', () => marcar(false));
    t.addEventListener('focusin', () => marcar(true));
    t.addEventListener('focusout', () => marcar(false));
    t.addEventListener('click', (e) => {
      if (!e.target.closest('a')) return;
      try { localStorage.setItem(CLAVE, key); } catch (_) { /* sin almacenamiento */ }
    });
  });
  document.querySelectorAll('.masthead-nav--caminos a[data-camino]').forEach((a) => {
    a.closest('.masthead-nav__item')?.addEventListener('click', (e) => {
      if (!e.target.closest('a')) return;
      try { localStorage.setItem(CLAVE, a.dataset.camino); } catch (_) { /* sin almacenamiento */ }
    });
  });
})();

// Visita guiada: «Te lo explico en un minuto» resalta cada parte de la portada
// con una ventanita. Sin JavaScript el enlace sigue llevando a /empieza-aqui/.
(() => {
  const lanzador = document.querySelector('.portal__ayuda a');
  if (!lanzador) return;
  const PASOS = [
    { arriba: true, sel: '.masthead-nav--caminos', titulo: 'El menú de arriba', texto: 'Tres caminos: leer, conocer a David y escribir. Pasa el ratón o toca cada uno para ver todo lo que contiene.' },
    { arriba: true, sel: '.explore-trigger', titulo: 'Menú completo', texto: 'Desde cualquier página: los tres caminos, redes, contacto y nuestros canales de WhatsApp, Telegram y Discord.' },
    { arriba: true, sel: '.header-search', titulo: 'Asistente', texto: 'Escribe lo que buscas (un libro, una herramienta, un concurso) y te llevo a la página.' },
    { arriba: true, sel: '.header-home', titulo: 'Volver al inicio', texto: 'Estés donde estés, la casita te trae de vuelta a esta portada.' },
    { sel: '.portal-tile[data-camino="reader"]', titulo: 'Busco libros para leer', texto: 'Miles de libros en español por género, autor y editorial, con las novedades de cada semana.' },
    { sel: '.portal-tile[data-camino="author"]', titulo: 'David Porto Díaz', texto: 'Mis novelas, fragmentos para leer gratis y dónde puedes encontrarme firmando.' },
    { sel: '.portal-tile[data-camino="writer"]', titulo: 'Soy escritor', texto: 'Herramientas gratis para revisar tu manuscrito, concursos abiertos, editoriales y lectores beta.' },
  ];
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let i = 0;
  let capa = null;
  let foco = null;
  let caja = null;
  let previo = null;
  let lista = [];

  // Se decide una vez al abrir y solo por presencia en el diseño (no por visibility): la
  // cabecera se oculta al hacer scroll y la lista no puede cambiar a mitad de la visita.
  const existe = (el) => el && el.getClientRects().length > 0;
  const pasos = () => PASOS.filter((p) => existe(document.querySelector(p.sel)));

  function colocar() {
    if (!capa) return;
    const paso = lista[i];
    const el = document.querySelector(paso.sel);
    const r = el.getBoundingClientRect();
    const m = 8;
    const fl = Math.max(4, r.left - m);
    const fr = Math.min(window.innerWidth - 4, r.right + m);
    const ancho = Math.min(340, window.innerWidth - 24);
    const alto = caja.offsetHeight;
    let alto_foco = r.height + m * 2;
    let top = r.bottom + m + 10;
    if (top + alto > window.innerHeight - 12) top = r.top - m - alto - 10;
    if (top < 12) {
      // No cabe ni encima ni debajo (tarjeta alta en móvil): la caja va abajo
      // y el foco se recorta a la parte que queda visible por encima.
      top = Math.max(12, window.innerHeight - alto - 12);
      alto_foco = Math.max(40, Math.min(alto_foco, top - 10 - (r.top - m)));
    }
    Object.assign(foco.style, { top: `${r.top - m}px`, left: `${fl}px`, width: `${fr - fl}px`, height: `${alto_foco}px` });
    const left = Math.min(Math.max(12, r.left + r.width / 2 - ancho / 2), window.innerWidth - ancho - 12);
    Object.assign(caja.style, { top: `${top}px`, left: `${left}px`, width: `${ancho}px` });
  }

  function pintar() {
    const paso = lista[i];
    caja.querySelector('.guia__paso').textContent = `${i + 1} de ${lista.length}`;
    caja.querySelector('.guia__titulo').textContent = paso.titulo;
    caja.querySelector('.guia__texto').textContent = paso.texto;
    caja.querySelector('[data-guia-atras]').hidden = i === 0;
    caja.querySelector('[data-guia-sigue]').textContent = i === lista.length - 1 ? 'Empezar' : 'Siguiente';
    if (paso.arriba) window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });
    else {
      const el = document.querySelector(paso.sel);
      const r = el.getBoundingClientRect();
      const libre = window.innerHeight - caja.offsetHeight - 40;
      // Si no cabe con la caja, se sube la tarjeta justo bajo la cabecera fija.
      if (r.height > libre) {
        const cab = document.querySelector('.masthead-sticky')?.getBoundingClientRect().bottom || 0;
        window.scrollTo({ top: window.scrollY + r.top - Math.max(cab, 0) - 16, behavior: reduce ? 'auto' : 'smooth' });
      } else el.scrollIntoView({ block: 'center', behavior: reduce ? 'auto' : 'smooth' });
    }
    colocar();
    window.setTimeout(colocar, reduce ? 0 : 450);
    caja.querySelector('[data-guia-sigue]').focus({ preventScroll: true });
  }

  function cerrar() {
    capa?.remove();
    capa = null;
    window.removeEventListener('resize', colocar);
    window.removeEventListener('scroll', colocar, true);
    document.removeEventListener('keydown', teclas, true);
    previo?.focus({ preventScroll: true });
  }

  function teclas(e) {
    if (e.key === 'Escape') { e.preventDefault(); cerrar(); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); avanzar(1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); avanzar(-1); }
    else if (e.key === 'Tab') {
      const botones = [...caja.querySelectorAll('button:not([hidden])')];
      const pos = botones.indexOf(document.activeElement);
      e.preventDefault();
      botones[(pos + (e.shiftKey ? -1 : 1) + botones.length) % botones.length].focus();
    }
  }

  function avanzar(d) {
    const n = i + d;
    if (n < 0) return;
    if (n >= lista.length) { cerrar(); return; }
    i = n;
    pintar();
  }

  function abrir() {
    if (capa) return false;
    lista = pasos();
    if (!lista.length) return false;
    previo = document.activeElement;
    i = 0;
    capa = document.createElement('div');
    capa.className = 'guia';
    capa.innerHTML = '<div class="guia__foco" aria-hidden="true"></div>'
      + '<div class="guia__caja" role="dialog" aria-modal="true" aria-labelledby="guia-titulo" aria-describedby="guia-texto">'
      + '<p class="guia__paso"></p><h2 class="guia__titulo" id="guia-titulo"></h2><p class="guia__texto" id="guia-texto"></p>'
      + '<div class="guia__botones"><button type="button" class="guia__cerrar" data-guia-cerrar>Saltar</button>'
      + '<button type="button" class="guia__atras" data-guia-atras>Anterior</button>'
      + '<button type="button" class="guia__sigue" data-guia-sigue>Siguiente</button></div></div>';
    document.body.appendChild(capa);
    foco = capa.querySelector('.guia__foco');
    caja = capa.querySelector('.guia__caja');
    capa.addEventListener('click', (e) => {
      if (e.target.closest('[data-guia-cerrar]')) cerrar();
      else if (e.target.closest('[data-guia-atras]')) avanzar(-1);
      else if (e.target.closest('[data-guia-sigue]')) avanzar(1);
      else if (!e.target.closest('.guia__caja')) cerrar();
    });
    window.addEventListener('resize', colocar);
    window.addEventListener('scroll', colocar, true);
    document.addEventListener('keydown', teclas, true);
    pintar();
    return true;
  }

  lanzador.addEventListener('click', (e) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    if (abrir()) e.preventDefault();
  });
})();
