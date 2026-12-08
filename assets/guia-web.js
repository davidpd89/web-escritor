/* Guía de la web por zonas con Driver.js 1.14 (MIT, https://github.com/kamranahmedse/driver.js),
   la misma librería que automatizasinhumo. La carga v1-shell.js en todas las páginas.
   - Primera visita a una zona: aviso discreto «¿Te enseño esta página?». La elección se guarda por zona
     en localStorage (CLAVE); «No volver a ofrecer» la apaga en toda la web.
   - El enlace «Guía de esta página» que se añade al pie (#guia) la abre siempre.
   - Driver.js (47 KB) y su CSS solo se descargan al empezar la guía.
   - Un paso cuyo bloque no está visible se salta; una zona con menos de dos pasos visibles no ofrece guía.
   - No compite con otros avisos: espera a que se cierren el banner de analítica y el popup de newsletter. */
(() => {
  'use strict';
  const CLAVE = 'dp-guia-web-v1';
  const ANCLA = 'guia';
  const DRIVER_JS = '/assets/vendor/driver/driver.js.iife.js?v=1';
  const DRIVER_CSS = '/assets/vendor/driver/driver.css?v=1';

  const ZONAS = [
    {
      id: 'inicio',
      ruta: /^\/(index\.html)?$/,
      pasos: [
        ['nav.masthead-nav', 'Todo empieza aquí', 'Desde este menú llegas a cada parte de la web: obras, autor, libros recomendados, herramientas, prensa y lectores beta.'],
        ['section.yale-home-issue', 'La obra actual', 'El libro más reciente: de qué va, dónde comprarlo y cómo leer el principio.'],
        ['section.yale-home-section--tools', 'Herramientas gratuitas', 'Utilidades para escribir y revisar un manuscrito, sin registro.'],
        ['section.home-events', 'Agenda', 'Presentaciones, firmas y encuentros, con fecha y lugar.'],
        ['section.yale-signup', 'Novedades por email', 'Solo lo importante: publicaciones, fragmentos y fechas. Te das de baja con un clic.'],
      ],
    },
    {
      id: 'catalogo',
      ruta: /^\/recomendaciones\/(index\.html)?$/,
      pasos: [
        ['[data-filter="q"]', 'Busca lo que quieras', 'Título, autor o ISBN. Las palabras valen en cualquier orden: «allende isabel» encuentra a Isabel Allende.'],
        ['#catalogue-refine', 'Afina la búsqueda', 'Tipo de libro, género, edad y formato. Los filtros se combinan entre sí.'],
        ['[data-filter="precio_formato"]', 'Precio y formato', 'Elige tapa dura, tapa blanda, Kindle o audiolibro y pon un precio mínimo o máximo.'],
        ['[data-catalogue-count]', 'Resultados', 'Cuántos libros cumplen tus filtros. La dirección de la página guarda la búsqueda: puedes compartirla.'],
        ['nav.section-context', 'Otras formas de explorar', 'Por géneros, autores, editoriales o el atlas literario.'],
      ],
    },
    {
      id: 'ficha',
      ruta: /^\/recomendaciones\/libros\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-book-heading', 'La ficha del libro', 'Título, autor, fecha de publicación y valoración.'],
        ['.catalogue-formats', 'Formatos y precios', 'Las ediciones disponibles, con su precio actual.'],
        ['.catalogue-buy-link', 'Dónde comprarlo', 'El enlace lleva a la tienda. Si compras, esta web recibe una pequeña comisión sin coste para ti.'],
        ['.catalogue-synopsis', 'Sinopsis', 'El texto de la editorial, para decidir si es tu próxima lectura.'],
        ['#related-books', 'Libros parecidos', 'Más lecturas del mismo autor o del mismo género.'],
      ],
    },
    {
      id: 'autor',
      ruta: /^\/recomendaciones\/autores\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'El autor', 'Quién es, de dónde viene y cuántos libros suyos hay en el catálogo.'],
        ['nav.catalogue-author-toc', 'En esta página', 'Salta directamente a la sección que te interese.'],
        ['#empezar', 'Por dónde empezar', 'Los libros más recomendables para empezar a leerle.'],
        ['#sagas', 'Sagas', 'El orden de lectura de cada serie.'],
        ['#author-books', 'Todos sus libros', 'Las ediciones disponibles, de la más reciente a la más antigua.'],
        ['#parecidos', 'Si te gusta', 'Otros autores que suelen gustar a sus lectores.'],
      ],
    },
    {
      id: 'general',
      ruta: /./,
      pasos: [
        ['header.site-header', 'Menú de la web', 'Desde la cabecera vuelves al inicio y llegas a cualquier sección.'],
        ['nav.section-context', 'Esta sección', 'Las páginas de la sección en la que estás.'],
        ['main h1', 'Esta página', 'Empieza por aquí: el título resume lo que vas a encontrar.'],
        ['footer.site-footer', 'Todo lo demás', 'En el pie están las obras, los recursos, la información de contacto y lo legal.'],
      ],
    },
  ];

  const ruta = location.pathname.replace(/\/index\.html$/, '/');
  const zona = ZONAS.find((z) => z.ruta.test(ruta));
  if (!zona) return;

  const leer = () => {
    try {
      return JSON.parse(localStorage.getItem(CLAVE) || '{}') || {};
    } catch {
      return {};
    }
  };
  const guardar = (cambio) => {
    try {
      localStorage.setItem(CLAVE, JSON.stringify({ ...leer(), ...cambio }));
    } catch {
      /* modo privado o almacenamiento lleno: la guía volverá a ofrecerse */
    }
  };

  const visible = (el) => el instanceof HTMLElement && el.getClientRects().length > 0
    && getComputedStyle(el).visibility !== 'hidden';
  const pasosVisibles = () => zona.pasos.flatMap(([selector, title, description]) => {
    const el = document.querySelector(selector);
    return visible(el) ? [{ element: el, popover: { title, description } }] : [];
  });

  let carga = null;
  const cargarDriver = () => {
    if (window.driver?.js?.driver) return Promise.resolve(window.driver.js.driver);
    if (carga) return carga;
    carga = new Promise((resolve, reject) => {
      if (!document.querySelector(`link[href="${DRIVER_CSS}"]`)) {
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = DRIVER_CSS;
        document.head.append(link);
      }
      const script = document.createElement('script');
      script.src = DRIVER_JS;
      script.onload = () => (window.driver?.js?.driver ? resolve(window.driver.js.driver) : reject(new Error('driver.js')));
      script.onerror = () => reject(new Error('driver.js'));
      document.head.append(script);
    });
    carga.catch(() => { carga = null; });
    return carga;
  };

  let aviso = null;
  const cerrarAviso = () => {
    aviso?.remove();
    aviso = null;
  };

  // Quien la abre no espera a la promesa: un fallo inesperado no debe quedar como rechazo sin atender.
  const lanzar = () => { empezar().catch(() => {}); };

  async function empezar() {
    cerrarAviso();
    const pasos = pasosVisibles();
    if (!pasos.length) return;
    const previo = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    let driver;
    try {
      driver = await cargarDriver();
    } catch {
      return; // sin red o bloqueado: la página sigue igual
    }
    const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
    driver({
      steps: pasos,
      showProgress: pasos.length > 1,
      progressText: '{{current}} de {{total}}',
      nextBtnText: 'Siguiente',
      prevBtnText: 'Anterior',
      doneBtnText: 'Terminar',
      closeBtnLabel: 'Cerrar la guía',
      popoverClass: 'dp-guia',
      animate: !quieto,
      smoothScroll: !quieto,
      allowKeyboardControl: true,
      onDestroyed: () => {
        guardar({ [zona.id]: 'visto' });
        (previo && previo.isConnected ? previo : document.querySelector('main'))?.focus?.({ preventScroll: true });
      },
    }).drive();
  }

  function ofrecer() {
    if (aviso || pasosVisibles().length < 2) return;
    aviso = document.createElement('aside');
    aviso.className = 'dp-guia-aviso';
    aviso.setAttribute('aria-label', 'Guía de esta página');
    aviso.innerHTML = '<p class="dp-guia-aviso__titulo">¿Te enseño esta página en medio minuto?</p>'
      + '<div class="dp-guia-aviso__acciones">'
      + '<button type="button" data-guia="empezar">Ver la guía</button>'
      + '<button type="button" data-guia="ahora-no">Ahora no</button>'
      + '<button type="button" data-guia="nunca">No volver a ofrecer</button>'
      + '</div>';
    aviso.addEventListener('click', (e) => {
      const accion = e.target.closest?.('[data-guia]')?.getAttribute('data-guia');
      if (accion === 'empezar') lanzar();
      if (accion === 'ahora-no') { guardar({ [zona.id]: 'no' }); cerrarAviso(); }
      if (accion === 'nunca') { guardar({ todo: 'no' }); cerrarAviso(); }
    });
    document.body.append(aviso);
  }

  // Otro aviso en pantalla (banner de analítica, popup de newsletter, asistente abierto): la guía espera.
  const hayOtroAviso = () => [...document.querySelectorAll('[data-analytics-consent-banner], dialog[open]')].some(visible);

  function enlazarPie() {
    // Pie actual: <nav aria-label="Información"><details>…<div class="ft-group__links"><a>…; se admite también una lista.
    const nav = document.querySelector('footer.site-footer nav[aria-label="Información"]')
      || document.querySelector('footer.site-footer nav');
    const grupo = nav?.querySelector('.ft-group__links, ul');
    if (!grupo || document.querySelector('[data-guia-enlace]')) return;
    const a = document.createElement('a');
    a.href = `#${ANCLA}`;
    a.dataset.guiaEnlace = '';
    a.textContent = 'Guía de esta página';
    if (grupo.tagName === 'UL') {
      const li = document.createElement('li');
      li.append(a);
      grupo.append(li);
    } else {
      grupo.append(a);
    }
  }

  const pedidaPorEnlace = () => {
    if (location.hash !== `#${ANCLA}`) return false;
    history.replaceState(null, '', location.pathname + location.search);
    return true;
  };

  function iniciar() {
    enlazarPie();
    addEventListener('hashchange', () => { if (pedidaPorEnlace()) lanzar(); });
    if (pedidaPorEnlace()) {
      lanzar();
      return;
    }
    const estado = leer();
    if (estado.todo === 'no' || estado[zona.id]) return;
    // Primero el contenido y los avisos propios de la página; la guía, después y sin estorbar.
    let intentos = 0;
    const probar = () => {
      if (leer()[zona.id] || leer().todo === 'no') return;
      if (hayOtroAviso()) {
        if (++intentos < 30) setTimeout(probar, 2000);
        return;
      }
      ofrecer();
    };
    setTimeout(probar, 4000);
  }

  const estilo = document.createElement('style');
  estilo.textContent = `
.dp-guia-aviso{position:fixed;left:1rem;bottom:1rem;z-index:var(--z-dialog,1000);max-width:min(22rem,calc(100vw - 2rem));
  background:var(--surface-page,#fff);color:var(--color-text,#171412);border:1px solid var(--color-border,rgba(0,0,0,.18));
  border-radius:.75rem;box-shadow:0 8px 28px rgba(0,0,0,.16);padding:.9rem 1rem;font-size:.95rem}
.dp-guia-aviso__titulo{margin:0 0 .6rem;font-weight:600}
.dp-guia-aviso__acciones{display:flex;flex-wrap:wrap;gap:.4rem}
.dp-guia-aviso button{font:inherit;font-size:.88rem;min-height:2.75rem;padding:.35rem .8rem;border-radius:999px;cursor:pointer;
  border:1px solid var(--color-border,rgba(0,0,0,.18));background:transparent;color:inherit}
.dp-guia-aviso button[data-guia="empezar"]{background:var(--color-accent,#0075b8);border-color:transparent;color:#fff}
.dp-guia-aviso button:focus-visible{outline:2px solid var(--focus-color,#4D372C);outline-offset:2px}
.driver-popover.dp-guia{background:var(--surface-page,#fff);color:var(--color-text,#171412);border-radius:.75rem;
  max-width:min(22rem,calc(100vw - 2rem))}
.driver-popover.dp-guia .driver-popover-title{font-size:1.05rem}
.driver-popover.dp-guia .driver-popover-description{color:var(--color-muted,#50565b)}
.driver-popover.dp-guia .driver-popover-footer button{text-shadow:none;border-radius:999px;padding:.4rem .9rem;min-height:2.75rem}
.driver-popover.dp-guia .driver-popover-next-btn{background:var(--color-accent,#0075b8);color:#fff;border-color:transparent}
@media print{.dp-guia-aviso{display:none}}`;
  document.head.append(estilo);

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar, { once: true });
  } else {
    iniciar();
  }
})();
