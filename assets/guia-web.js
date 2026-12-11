/* Guía de la web por zonas con Driver.js 1.14 (MIT, https://github.com/kamranahmedse/driver.js),
   la misma librería que automatizasinhumo. La carga v1-shell.js en todas las páginas.
   - Al entrar en una zona se ofrece la guía con un aviso discreto «¿Te enseño esta página?» hasta que se
     ve entera hasta el último paso (se guarda por zona en localStorage, CLAVE); cerrarla antes la aplaza. «Ahora no» solo vale para esta sesión
     (sessionStorage); «No volver a ofrecer» la apaga en toda la web.
   - Botón redondo «?» fijo abajo a la izquierda en las zonas con guía propia: la abre cuando se quiera.
   - El enlace «Guía de esta página» que se añade al pie (#guia-de-esta-pagina) la abre siempre.
   - Driver.js (47 KB) y su CSS solo se descargan al empezar la guía.
   - Un paso cuyo bloque no está visible se salta; una zona con menos de dos pasos visibles no ofrece guía.
   - No compite con otros avisos: espera a que se cierren el banner de analítica y el popup de newsletter. */
(() => {
  'use strict';
  const CLAVE = 'dp-guia-web-v1';
  const ANCLA = 'guia-de-esta-pagina'; // «guia» ya es una sección del Club (id duplicado, pa11y)
  const DRIVER_JS = '/assets/vendor/driver/driver.js.iife.js?v=1';
  const DRIVER_CSS = '/assets/vendor/driver/driver.css?v=1';
  // Estilos en fichero aparte: el CSP (style-src 'self') bloquea un <style> inyectado.
  const GUIA_CSS = '/assets/guia-web.css?v=2';
  // Promesa que se cumple cuando la hoja ya se aplica (o falla): quien mide posiciones espera a tener estilos.
  const enlazarCss = (href) => {
    let link = document.querySelector(`link[href="${href}"]`);
    if (link && link.sheet) return Promise.resolve();
    if (!link) {
      link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = href;
      document.head.append(link);
    }
    return new Promise((ok) => {
      link.addEventListener('load', ok, { once: true });
      link.addEventListener('error', ok, { once: true });
    });
  };

  const ZONAS = [
    {
      id: 'inicio',
      ruta: /^\/(index\.html)?$/,
      pasos: [
        ['.dp-portal-intro', 'Tú decides', 'La portada reparte la web en tres caminos: mis novelas, recursos para escribir y libros para leer.'],
        ['.dp-portal-card--author', 'Mis novelas', 'Las tres historias publicadas: de qué va cada una, fragmentos y dónde comprarlas.'],
        ['.dp-portal-card--writers', 'Para escritores', 'Herramientas gratuitas para revisar un manuscrito, editoriales y convocatorias literarias.'],
        ['.dp-portal-card--readers', 'Tu próxima lectura', 'Más de 21.000 libros recomendados, con filtros, novedades y lecturas por estado de ánimo.'],
        ['nav.dp-portal-secondary', 'Más recursos', 'Quién soy, el test de lectura, los libros por emociones y la comunidad de lectores.'],
      ],
    },
    {
      id: 'catalogo',
      aSolicitud: true,
      ruta: /^\/recomendaciones\/(index\.html)?$/,
      pasos: [
        ['[data-filter="q"]', 'Busca lo que quieras', 'Título, autor o ISBN. Las palabras valen en cualquier orden: «allende isabel» encuentra a Isabel Allende.'],
        ['#catalogue-refine', 'Afina la búsqueda', 'Tipo de libro, género, edad y formato. Los filtros se combinan entre sí.'],
        // En móvil los filtros van plegados en un cajón: el paso señala el botón que lo abre (en escritorio no se ve y se salta).
        ['[data-catalogue-refine-toggle]', 'Filtros', 'Abre el cajón de filtros: tipo de libro, género, edad, formato y precio. Se combinan entre sí.'],
        ['[data-filter="precio_formato"]', 'Precio y formato', 'Elige tapa dura, tapa blanda, Kindle o audiolibro y pon un precio mínimo o máximo.'],
        ['[data-catalogue-views]', 'Cambia de vista', 'Ya publicados, novedades de los últimos 7 días, próximos lanzamientos o todo junto.'],
        ['[data-catalogue-count]', 'Resultados', 'Cuántos libros cumplen tus filtros. La dirección de la página guarda la búsqueda: puedes compartirla.'],
        ['nav.section-context', 'Otras formas de explorar', 'Por géneros, autores, editoriales o el atlas literario.'],
      ],
    },
    {
      id: 'ficha',
      aSolicitud: true,
      ruta: /^\/recomendaciones\/libros\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-book-heading', 'La ficha del libro', 'Título, autor, fecha de publicación y valoración.'],
        ['.catalogue-formats', 'Formatos y precios', 'Las ediciones disponibles, con su precio actual.'],
        ['.catalogue-buy-link', 'Dónde comprarlo', 'El enlace lleva a la tienda. Si compras, esta web recibe una pequeña comisión sin coste para ti.'],
        ['.catalogue-synopsis', 'Sinopsis', 'El texto de la editorial, para decidir si es tu próxima lectura.'],
        ['#related-books', 'Libros parecidos', 'Lecturas de otros autores con algo en común; cada una dice qué comparte con esta.'],
      ],
    },
    {
      id: 'generos',
      ruta: /^\/recomendaciones\/generos\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'Libros por género', 'Cada género tiene su página con novedades y próximos lanzamientos.'],
        ['section[aria-labelledby="genres-list"]', 'Elige un género', 'Elige uno para ver sus libros; debajo de cada uno verás cuántos hay y cuántos están por salir.'],
        ['.catalogue-end', '¿Prefieres filtrar?', 'En el buscador de libros combinas género, edad, formato y precio.'],
      ],
    },
    {
      id: 'genero',
      aSolicitud: true,
      ruta: /^\/recomendaciones\/generos\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'Este género', 'Cuántos libros hay y de qué va el género en el catálogo.'],
        ['section[aria-labelledby="genre-upcoming"]', 'Próximos lanzamientos', 'Lo que está por salir, del más cercano al más lejano.'],
        ['section[aria-labelledby="genre-recent"]', 'Novedades', 'Lo publicado en las últimas semanas.'],
        ['section[aria-labelledby="genre-latest"]', 'Más libros', 'El resto de ediciones recientes del género.'],
        ['section[aria-labelledby="genre-faq"]', 'Preguntas frecuentes', 'Respuestas rápidas sobre el género.'],
      ],
    },
    {
      id: 'autor',
      aSolicitud: true,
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
      id: 'autores',
      ruta: /^\/recomendaciones\/autores\/?$/,
      pasos: [
        ['header.catalogue-hero', 'Los autores', 'Todos los autores con libros en el catálogo, cada uno con su página.'],
        ['[data-filter="q"]', 'Busca un autor', 'Por nombre o apellido, en cualquier orden.'],
        ['[data-filter="estado"]', 'Con libros o por salir', 'Muestra los que tienen libros publicados, los que tienen próximos lanzamientos o todos.'],
        ['[data-filter="orden"]', 'Ordena la lista', 'Por su último libro, por nombre o por año de nacimiento.'],
        ['[data-catalogue-count]', 'Resultados', 'Cuántos autores cumplen tus filtros.'],
      ],
    },
    {
      id: 'sellos',
      ruta: /^\/recomendaciones\/editoriales\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'Las editoriales', 'Los sellos con libros en el catálogo.'],
        ['form[data-index-filters]', 'Encuentra un sello', 'Escribe parte del nombre para filtrar la lista.'],
        ['section[aria-labelledby="publishers-list"]', 'Elige uno', 'Cada sello tiene su página con sus novedades y próximos lanzamientos.'],
      ],
    },
    {
      id: 'sello',
      aSolicitud: true,
      ruta: /^\/recomendaciones\/editoriales\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'Esta editorial', 'Qué publica y cuántos libros suyos hay en el catálogo.'],
        ['section[aria-labelledby="publisher-context"]', 'Sobre el sello', 'Grupo, línea editorial y enlaces útiles.'],
        ['section[aria-labelledby="publisher-books"]', 'Sus libros', 'Las ediciones del sello, de la más reciente a la más antigua.'],
      ],
    },
    {
      id: 'atlas',
      ruta: /^\/atlas-literario\/?$/,
      pasos: [
        ['header.catalogue-hero', 'El atlas literario', 'Destinos literarios y los libros que ocurren en ellos.'],
        ['#atlas-search-form', 'Busca un lugar', 'Escribe un lugar, una ciudad, una obra o un autor, o filtra por país.'],
        ['ul.atlas-grid', 'Los lugares', 'Cada destino tiene su página: los libros que ocurren allí y qué es real y qué es ficción.'],
      ],
    },
    {
      id: 'convocatorias',
      ruta: /^\/convocatorias-escritores\/?$/,
      pasos: [
        ['header.tool-hero', 'Concursos y convocatorias', 'Premios y convocatorias abiertas para escritores, con su fecha de cierre.'],
        ['section.tool-finder', 'Filtra', 'Busca por nombre o filtra por tipo, género y situación.'],
        ['section[data-radar-section="active"]', 'Abiertas', 'Las que aún admiten obras, de la que cierra antes a la que cierra después.'],
        ['section[data-radar-section="expired"]', 'Cerradas', 'Las que ya cerraron, para tenerlas en cuenta en la próxima edición.'],
      ],
    },
    {
      id: 'editoriales',
      ruta: /^\/editoriales\/?$/,
      pasos: [
        ['header.tool-hero', 'Guía de editoriales', 'Editoriales en español, con lo que publican.'],
        ['section.tool-finder', 'Filtra', 'Busca por nombre o filtra por género.'],
        ['.id-cards', 'Las editoriales', 'Cada ficha resume qué publica la editorial, con sus fuentes.'],
      ],
    },
    {
      id: 'novedades-semana',
      aSolicitud: true,
      ruta: /^\/recomendaciones\/novedades-de-la-semana\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'Novedades de la semana', 'Los libros con fecha de salida esta semana, de lunes a domingo.'],
        ['section[aria-labelledby="week-genres"]', 'Géneros de la semana', 'Elige un género para ver sus novedades y lo que está por salir.'],
        ['section[aria-labelledby^="week-20"]', 'Día a día', 'Qué libros salen cada día y cuántos hay previstos.'],
        ['section[aria-labelledby="week-ahead"]', 'Lo que viene', 'Los lanzamientos anunciados para las próximas semanas.'],
      ],
    },
    {
      id: 'emociones',
      ruta: /^\/recomendaciones\/emociones\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'Libros por emoción', 'Busca lecturas por la experiencia que te apetece, más allá del género.'],
        ['section[aria-labelledby="moods-list"]', '¿Qué te apetece sentir?', 'Elige una emoción para ver una selección de libros y sus novedades.'],
        ['section[aria-labelledby="mood-method"]', 'Cómo los elegimos', 'Qué criterios usamos para relacionar cada libro con una emoción.'],
      ],
    },
    {
      id: 'emocion',
      aSolicitud: true,
      ruta: /^\/recomendaciones\/emociones\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-author-hero', 'Esta emoción', 'Qué tienen en común estas lecturas y cuántas recoge el catálogo.'],
        ['section[aria-labelledby="mood-start"]', 'Por dónde empezar', 'Una selección corta para empezar sin recorrer todo el catálogo.'],
        ['section[aria-labelledby="mood-recent"]', 'Novedades', 'Publicaciones recientes relacionadas con esta emoción.'],
        ['section[aria-labelledby="mood-genres"]', 'Géneros relacionados', 'Los géneros con más libros asociados a esta emoción.'],
        ['section[aria-labelledby="mood-authors"]', 'Autores', 'Quién tiene más libros asociados a esta emoción en el catálogo.'],
      ],
    },
    {
      id: 'herramientas',
      ruta: /^\/herramientas\/?$/,
      pasos: [
        ['header.v1-masthead', 'Herramientas gratuitas', 'Para escribir, revisar un manuscrito, publicar y preparar actividades de lectura.'],
        ['section.tool-finder', '¿Qué necesitas hacer?', 'Filtra por tarea o quédate solo con las que funcionan en tu navegador.'],
        ['section[data-tool-section]', 'Antes de abrir una', 'Cada tarjeta explica para qué sirve y si procesa los datos solo en tu navegador.'],
      ],
    },
    {
      id: 'herramienta',
      ruta: /^\/herramientas\/[^/]+\/?$/,
      pasos: [
        ['header.tool-hero', 'Para qué sirve', 'Qué hace esta herramienta y en qué tareas puede ayudarte.'],
        ['section.tool-panel:not(.tool-caveat)', 'Empieza aquí', 'Pega tu texto o rellena los campos que necesite para darte el resultado.'],
        ['section.tool-caveat', 'Cómo leer el resultado', 'Sus límites: úsala como pista, no como juicio.'],
      ],
    },
    {
      id: 'obras',
      ruta: /^\/libros\/?$/,
      pasos: [
        ['header.v1-masthead', 'Obras publicadas', 'Las novelas de David Porto Díaz y las antologías en las que participa.'],
        ['#las-manecillas-del-recuerdo', 'Las manecillas del recuerdo', 'Sinopsis, datos de la edición y dónde comprarla.'],
        ['#obra-publicada', 'Samuel entre mundos', 'Su primera novela: sinopsis y dónde conseguirla.'],
        ['.books-stage-anthology', 'Antologías', 'Libros colectivos en los que hay relatos suyos.'],
        ['#recursos', 'Para lectores y prensa', 'Material para clubes de lectura, una guía imprimible y el kit de prensa.'],
      ],
    },
    {
      id: 'comunidad',
      ruta: /^\/comunidad\/?$/,
      pasos: [
        ['section.community-hero', 'La comunidad lectora', 'Novedades de libros y lecturas compartidas en Telegram o Discord, gratis.'],
        ['#telegram', 'Telegram', 'Solo avisos, sin conversación: nadie ve tu número. Con la carpeta te unes a todos.'],
        ['#discord', 'Discord', 'Avisos que silencias canal a canal, foros para pedir recomendaciones y club de lectura.'],
        ['section.community-how', 'Tú eliges los avisos', 'Resumen diario, próximos lanzamientos o aviso libro a libro por género; sales cuando quieras.'],
        ['section.community-other', 'Otras formas de seguir', 'El catálogo, las redes sociales y el perfil del autor en Amazon.'],
      ],
    },
    {
      id: 'lectores-beta',
      ruta: /^\/lectores-beta\/?$/,
      pasos: [
        ['header.article-header', 'Lectores beta', 'Lee material inédito del autor y ayúdale a mejorarlo con tu opinión.'],
        ['#lectores-beta-form', 'Apúntate', 'Deja tu correo y, de vez en cuando, te llegará material inédito. Es una lista aparte de la newsletter.'],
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

  const SESION = `${CLAVE}:ahora-no`;
  const aplazadaEnSesion = () => {
    try {
      return sessionStorage.getItem(SESION) === zona.id || sessionStorage.getItem(SESION) === '*';
    } catch {
      return false;
    }
  };
  const aplazarEnSesion = () => {
    try {
      sessionStorage.setItem(SESION, zona.id);
    } catch {
      /* sin almacenamiento: se volverá a ofrecer en la siguiente página */
    }
  };
  // Ya no hay que ofrecerla: vista en esta zona, apagada en toda la web o aplazada en esta sesión.
  const noOfrecer = () => {
    const estado = leer();
    return estado.todo === 'no' || estado[zona.id] === 'visto' || aplazadaEnSesion();
  };

  // Visible de verdad: con caja, sin visibility:hidden y sin opacidad 0 (propia o heredada si el navegador lo sabe).
  const visible = (el) => {
    if (!(el instanceof HTMLElement) || !el.isConnected) return false;
    const caja = el.getBoundingClientRect();
    if (caja.width <= 0 || caja.height <= 0) return false; // con caja de verdad, no un bloque vacío
    if (typeof el.checkVisibility === 'function') {
      return el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
    }
    if (getComputedStyle(el).visibility !== 'visible') return false;
    // Sin checkVisibility: la opacidad 0 de un antepasado también lo oculta.
    for (let nodo = el; nodo; nodo = nodo.parentElement) {
      if (Number(getComputedStyle(nodo).opacity) === 0) return false;
    }
    return true;
  };
  // Un selector puede casar con una copia oculta (móvil/escritorio): se usa la primera que se ve.
  const pasosVisibles = () => zona.pasos.flatMap(([selector, title, description]) => {
    const el = [...document.querySelectorAll(selector)].find(visible);
    return el ? [{ element: el, popover: { title, description } }] : [];
  });

  let carga = null;
  const cargarDriver = () => {
    if (window.driver?.js?.driver) return Promise.resolve(window.driver.js.driver);
    if (carga) return carga;
    carga = new Promise((resolve, reject) => {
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
  let boton = null;
  let observadorAviso = null;
  const cerrarAviso = () => {
    observadorAviso?.disconnect();
    observadorAviso = null;
    aviso?.remove();
    aviso = null;
    if (boton) boton.hidden = false;
  };

  // Quien la abre no espera a la promesa: un fallo inesperado no debe quedar como rechazo sin atender.
  const lanzar = () => { empezar().catch((error) => { console.warn('[guia] no se pudo abrir', error); }); };

  // Una sola guía a la vez; si la página cruza el corte móvil/escritorio los pasos cambian de bloque,
  // así que la guía abierta se cierra sin marcarla vista, aunque ya estuviera en el último paso.
  let activa = null;
  let abriendo = false;
  let cierrePorCorte = false;
  const corte = matchMedia('(max-width: 900px)');
  const alCruzarCorte = () => {
    if (!activa) return;
    cierrePorCorte = true;
    activa.destroy();
  };
  if (typeof corte.addEventListener === 'function') corte.addEventListener('change', alCruzarCorte);

  async function empezar() {
    if (activa || abriendo || pasosVisibles().length < 2) return;
    // El foco se toma antes de quitar el aviso: si estaba en él, se perdería al quitarlo.
    const foco = document.activeElement;
    cerrarAviso();
    abriendo = true;
    try {
      await abrir(foco instanceof HTMLElement && foco.isConnected ? foco : null);
    } finally {
      abriendo = false;
    }
  }

  async function abrir(previo) {
    let driver;
    try {
      // Sin sus estilos Driver.js mide cajas falsas: se esperan las dos hojas antes de arrancar.
      await Promise.all([enlazarCss(GUIA_CSS), enlazarCss(DRIVER_CSS)]);
      driver = await cargarDriver();
    } catch {
      return; // sin red o bloqueado: la página sigue igual
    }
    // Los pasos se resuelven ahora, no antes de la descarga: la pantalla puede haber cruzado el corte.
    const pasos = pasosVisibles();
    if (pasos.length < 2) return;
    const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
    let completa = false;
    cierrePorCorte = false;
    activa = driver({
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
      // El bloque resaltado no recibe clics: un toque para pasar de paso no debe seguir un enlace.
      disableActiveInteraction: true,
      // Solo cuenta como vista si se llegó al último paso; cerrarla antes (Escape, ×) solo la aplaza en la sesión.
      onHighlighted: (_el, _paso, { driver: d }) => { completa = completa || d.isLastStep(); },
      onDestroyed: () => {
        activa = null;
        if (completa && !cierrePorCorte) guardar({ [zona.id]: 'visto' });
        else aplazarEnSesion();
        // main no siempre es enfocable: si el foco anterior ya no está, vuelve al botón de la guía.
        const destino = previo && previo.isConnected && visible(previo) ? previo : boton;
        destino?.focus?.({ preventScroll: true });
      },
    });
    try {
      activa.drive();
    } catch (error) {
      // Una excepción aquí no debe dejar la guía marcada como abierta para siempre.
      try { activa?.destroy(); } finally { activa = null; }
      console.warn('[guia] no se pudo abrir', error);
    }
  }

  // Se comprueba antes y después de esperar el CSS: en ese rato pueden abrir la guía o cambiar la pantalla.
  const puedeOfrecer = () => !aviso && !activa && !abriendo && !noOfrecer() && pasosVisibles().length >= 2;
  let ofreciendo = false;
  async function ofrecer() {
    if (ofreciendo || !puedeOfrecer()) return;
    // Sin su CSS el aviso no es fijo: medirlo antes daría una caja falsa y luego taparía el foco sin enterarse.
    ofreciendo = true;
    try {
      await enlazarCss(GUIA_CSS);
    } finally {
      ofreciendo = false;
    }
    if (!puedeOfrecer()) return;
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
      if (accion === 'ahora-no') { aplazarEnSesion(); cerrarAviso(); }
      if (accion === 'nunca') { guardar({ todo: 'no' }); cerrarAviso(); }
    });
    if (boton) boton.hidden = true; // el aviso ocupa su sitio
    document.body.append(aviso);
    // Si cambia su caja (fuente cargada, zoom, texto), se vuelve a comprobar el foco.
    if (typeof ResizeObserver === 'function') {
      observadorAviso = new ResizeObserver(() => recolocar(aviso));
      observadorAviso.observe(aviso);
    }
    apartarDelFoco();
  }

  // Botón «?» para abrir la guía cuando se quiera. Solo en zonas con guía propia: la genérica cubre páginas
  // con barras fijas abajo (fragmentos) y ahí basta el enlace del pie.
  async function ponerBoton() {
    if (boton || zona.id === 'general' || pasosVisibles().length < 2) return;
    await enlazarCss(GUIA_CSS); // sin su CSS no es fijo
    if (boton || pasosVisibles().length < 2) return;
    boton = document.createElement('button');
    boton.type = 'button';
    boton.className = 'dp-guia-boton';
    boton.setAttribute('aria-label', 'Guía de esta página');
    boton.title = 'Guía de esta página';
    boton.innerHTML = '<span aria-hidden="true">?</span>';
    boton.hidden = Boolean(aviso);
    boton.addEventListener('click', lanzar);
    document.body.append(boton);
    apartarDelFoco();
  }

  // WCAG 2.4.11: el aviso fijo no tapa lo que tiene el foco; se aparta fuera de la pantalla (transform, no
  // visibility, para que siga en el orden de tabulación).
  let apartando = false;
  function recolocar(fijo) {
    if (!fijo || !fijo.isConnected) return;
    const activo = document.activeElement;
    const sumidero = activo && activo.tagName === 'MAIN' && activo.tabIndex === -1;
    if (!activo || activo === document.body || fijo.contains(activo) || sumidero) {
      fijo.style.transform = '';
      return;
    }
    // offset*: posición de reposo, sin el transform aplicado.
    const caja = { left: fijo.offsetLeft, top: fijo.offsetTop, right: fijo.offsetLeft + fijo.offsetWidth, bottom: fijo.offsetTop + fijo.offsetHeight };
    const r = activo.getBoundingClientRect();
    const tapa = r.width > 0 && r.height > 0 && r.right > caja.left && r.left < caja.right && r.bottom > caja.top && r.top < caja.bottom;
    fijo.style.transform = tapa ? `translateY(${window.innerHeight - caja.top + 24}px)` : '';
  }
  const recolocarAviso = () => { recolocar(aviso); recolocar(boton); };
  let pendiente = false;
  const programar = () => {
    recolocarAviso(); // en el acto, y otra vez cuando acabe el scroll al foco
    if (pendiente) return;
    pendiente = true;
    setTimeout(() => { pendiente = false; recolocarAviso(); }, 30); // tras el scroll al foco
  };
  function apartarDelFoco() {
    if (apartando) return;
    apartando = true;
    document.addEventListener('focusin', programar);
    document.addEventListener('focusout', () => setTimeout(programar, 0));
    window.addEventListener('scroll', programar, { passive: true });
    programar();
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
    if (!document.getElementById(ANCLA)) a.id = ANCLA; // nunca un id repetido; el ancla existe (pa11y avisa de enlaces a anclas inexistentes); el hash lo quita pedidaPorEnlace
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
    // El botón no estorba: se pone en cuanto la página está cargada.
    if (leer().todo !== 'no') setTimeout(() => { void ponerBoton(); }, 1500);
    // Donde hay libros a la venta no se ofrece sola: taparía tarjetas y botones de compra (revisión GPT
    // 11/12). Queda el botón «?» y el enlace del pie.
    if (zona.aSolicitud || noOfrecer()) return;
    // Primero el contenido y los avisos propios de la página; la guía, después y sin estorbar. Sin tope de
    // espera: si el banner de analítica sigue abierto, se ofrece en cuanto se cierre.
    const probar = () => {
      if (noOfrecer()) return;
      if (hayOtroAviso()) {
        setTimeout(probar, 2000);
        return;
      }
      void ofrecer();
    };
    setTimeout(probar, 4000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar, { once: true });
  } else {
    iniciar();
  }
})();
