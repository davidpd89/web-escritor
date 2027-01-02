/* Guía de la web por zonas con Driver.js 1.14 (MIT, https://github.com/kamranahmedse/driver.js),
   la misma librería que automatizasinhumo. La carga v1-shell.js en todas las páginas.
   - La primera vez que se entra en la web (nada guardado) la guía se abre sola, una vez (P10-10, 19/12).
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
  const GUIA_CSS = '/assets/guia-web.css?v=4';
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

  // Explicación filtro a filtro, solo para quien la pide en el paso «Los filtros».
  const FILTROS = [
    ['[data-facet-group="tipo"]', 'Género', 'Lo primero que conviene marcar: novela, cómic, infantil, ensayo…'],
    ['[data-facet-group="gen"]', 'Subgénero', 'Para concretar. Si arriba marcas novela, aquí puedes quedarte solo con la negra.'],
    ['[data-facet-group="formato"]', 'Formato y precio', 'Por ejemplo, bolsillo por menos de 10 €. El precio es el del formato que marques.'],
    ['[data-facet-group="edicion"]', 'Edición', 'Ediciones especiales, limitadas, ilustradas o de coleccionista. Útil para un regalo.'],
    ['[data-facet-group="saga"]', 'Sagas', 'Solo libros que forman parte de una serie, puestos en orden de lectura.'],
    ['[data-facet-group="suscripcion"]', 'Kindle+', 'Los que entran en la suscripción Kindle+ (antes Unlimited).'],
    ['[data-facet-group="pantalla"]', 'Película, serie o música', 'Libros que tienen película o serie, o la banda sonora en Amazon Music.'],
    ['[data-facet-group="idioma"]', 'Traducido a', 'Libros que también existen en otro idioma. Por ejemplo, para leer el mismo en inglés.'],
  ];

  const ZONAS = [
    {
      id: 'inicio',
      ruta: /^\/(index\.html)?$/,
      pasos: [
        ['nav.masthead-nav', 'Todo empieza aquí', 'Desde este menú llegas a cada parte de la web: obras, autor, libros recomendados, herramientas, prensa y lectores beta.'],
        // Portada por caminos (#2552): un paso por puerta y la ayuda de «Empieza aquí».
        ['.portal-tile:has(a[href="/recomendaciones/"])', 'Si buscas qué leer', 'El catálogo de libros en español por género, autor y editorial, con las novedades.'],
        ['.portal-tile:has(a[href="/david-porto-diaz/"])', 'Las novelas de David', 'Sus libros, dónde firma y lo que hay detrás de cada historia.'],
        ['.portal-tile:has(a[href="/herramientas/"])', 'Si escribes', 'Herramientas gratuitas para revisar tu manuscrito, concursos abiertos y tus primeros lectores.'],
        ['.portal__ayuda', '¿Por dónde empiezo?', 'Si dudas, aquí tienes la web explicada en un minuto.'],
      ],
    },
    {
      id: 'catalogo',
      ruta: /^\/recomendaciones\/(index\.html)?$/,
      pasos: [
        // Orden de la página, de arriba abajo (David, 01/01): menú y sus grupos, semana, búsqueda, filtros y resultados.
        ['nav.section-context', 'El menú de arriba', 'Desde aquí llegas a todo: el catálogo, los autores, las editoriales y el atlas. Los que llevan flecha se despliegan.'],
        ['#section-menu-0', 'Dentro de Catálogo', 'Las novedades y lo que está por salir, los libros por categoría y los que puedes leer en Kindle, escuchar o ver en pantalla.', { abre: '[aria-controls="section-menu-0"]' }],
        ['#section-menu-1', 'Dentro de Autores', 'Quién hay detrás de cada libro: autores, traductores, ilustradores y voces. Y quién lo llevó a la pantalla: actores, directores y músicos.', { abre: '[aria-controls="section-menu-1"]' }],
        ['.catalogue-views__week', 'Resumen de la semana', 'Los libros que salen estos días, reunidos en una página. Buena parada si solo quieres ver qué hay de nuevo.'],
        ['[data-filter="q"]', 'Busca un libro', 'Escribe un título, un autor o un ISBN.'],
        ['[data-catalogue-show-only]', 'Tipo de libro', 'Un toque y ves solo novela, cómic, infantil, cocina…'],
        ['#catalogue-refine', 'Los filtros', 'Para afinar: género, formato, precio, sagas… Puedes marcar varios a la vez.', { mas: FILTROS }],
        // En móvil los filtros van plegados en un cajón: el paso señala el botón que lo abre (en escritorio no se ve y se salta).
        ['[data-catalogue-refine-toggle]', 'Los filtros', 'Toca aquí para afinar: género, formato, precio, sagas… Puedes marcar varios a la vez.', { mas: FILTROS }],
        ['[data-catalogue-views]', 'Próximamente y formatos', 'Activa «Incluir próximamente» para ver también lo que aún no ha salido. Kindle, Audiolibros, Películas y Música abren su propia página.'],
        ['[data-filter="orden"]', 'Ordena los resultados', 'Los más recientes, los más baratos en cada formato, los mejor valorados… Debajo tienes los libros.'],
      ],
    },
    {
      id: 'ficha',
      ruta: /^\/recomendaciones\/libros\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-book-heading', 'La ficha del libro', 'Lo esencial de un vistazo: quién lo escribe, cuándo sale y qué nota le dan los lectores.'],
        ['.catalogue-formats', 'Formatos y precios', 'Tapa dura, bolsillo, Kindle o audiolibro: compara precios antes de elegir.'],
        ['.catalogue-buy-link', 'Dónde comprarlo', 'Te lleva a la tienda.'],
        ['.catalogue-synopsis', 'Sinopsis', 'De qué va, contado por la editorial. Léela para saber si es para ti.'],
        ['#related-books', 'Libros parecidos', '¿Te ha gustado? Desliza para ver otros libros parecidos, con su nota y su precio.'],
      ],
    },
    {
      id: 'autor',
      ruta: /^\/recomendaciones\/autores\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-book-heading', 'El autor', 'Quién es, de dónde es y cuántos libros suyos tenemos.'],
        ['nav.bk-pestanas', 'En esta página', 'Toca una sección para ir directo a ella.'],
        ['#empezar', 'Por dónde empezar', 'Si nunca le has leído, empieza por uno de estos.'],
        ['#sagas', 'Sagas', 'En qué orden leer cada serie, para no perderte nada.'],
        ['#author-books', 'Todos sus libros', 'Todo lo suyo que tenemos, de lo más nuevo a lo más antiguo.'],
        ['#parecidos', 'Si te gusta', 'Otros autores que suelen gustar a quien le lee.'],
      ],
    },
    {
      id: 'autores',
      ruta: /^\/recomendaciones\/autores\/?$/,
      pasos: [
        ['header.catalogue-heading', 'Los autores', 'Todos los autores con libros aquí. Cada uno tiene su página con sus libros y por dónde empezar.'],
        ['[data-filter="q"]', 'Busca un autor', 'Escribe el nombre o el apellido.'],
        ['[data-catalogue-views]', 'Incluir próximamente', 'Enciéndelo para ver también a los que tienen un libro por salir.'],
        ['[data-filter="orden"]', 'Ordena la lista', 'Por su libro más reciente, por orden alfabético o por edad.'],
        ['[data-catalogue-count]', 'Resultados', 'Cuántos autores quedan con lo que has elegido.'],
      ],
    },
    {
      id: 'sellos',
      ruta: /^\/recomendaciones\/editoriales\/?$/,
      pasos: [
        ['header.catalogue-heading', 'Las editoriales', 'Las editoriales con libros aquí, cada una con su página.'],
        // Desde #2262 el índice usa el mismo componente que autores: el buscador es [data-filter="q"] (en móvil también a la vista).
        ['[data-filter="q"]', 'Encuentra un sello', 'Escribe su nombre.'],
        ['.catalogue-grid', 'Elige uno', 'Toca una para ver qué acaba de publicar y qué va a sacar.'],
      ],
    },
    {
      id: 'sello',
      ruta: /^\/recomendaciones\/editoriales\/[^/]+\/?$/,
      pasos: [
        ['header.catalogue-book-heading', 'Esta editorial', 'Qué tipo de libros publica y cuántos suyos tenemos.'],
        ['section[aria-labelledby="publisher-context"]', 'Sobre el sello', 'A qué grupo pertenece, qué línea sigue y dónde saber más.'],
        ['section[aria-labelledby="publisher-books"]', 'Sus libros', 'Sus libros, de lo más nuevo a lo más antiguo.'],
      ],
    },
    {
      id: 'atlas',
      ruta: /^\/atlas-literario\/?$/,
      pasos: [
        ['header.catalogue-hero', 'El atlas literario', 'Lugares reales donde pasan los libros: para leer antes de viajar o viajar sin moverte.'],
        ['.catalogue-search-area', 'Busca una ciudad', 'Escribe una ciudad, un autor o un libro, o filtra por país.'],
        ['ul.atlas-grid', 'Las ciudades', 'Toca una ciudad para ver sus autores, los libros que pasan en ella y sus lugares.'],
      ],
    },
    {
      id: 'convocatorias',
      ruta: /^\/convocatorias-escritores\/?$/,
      pasos: [
        ['header.catalogue-heading', 'Concursos literarios', 'Premios, concursos y becas con el plazo abierto, comprobados con sus bases.'],
        ['.catalogue-filters', 'Filtra', 'Por género, premio, quién puede participar o cómo se envía la obra.'],
        ['.catalogue-views', 'Los que ya cerraron', 'Activa «Incluir cerrados» para ver los del último año: casi todos vuelven a convocarse.'],
        ['ul.catalogue-grid', 'Los concursos', 'Del que cierra antes al que cierra después. «Ver bases» abre la página oficial.'],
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
      ruta: /^\/recomendaciones\/novedades-de-la-semana\/?$/,
      pasos: [
        ['header.bk-continuacion', 'Novedades de la semana', 'Todo lo que sale esta semana, de lunes a domingo.'],
        ['section[aria-labelledby="week-genres"]', 'Géneros de la semana', 'Toca un género para ver solo sus novedades.'],
        ['section[aria-labelledby^="week-20"]', 'Día a día', 'Qué sale cada día, para no perderte el que esperas.'],
        ['section[aria-labelledby="week-ahead"]', 'Lo que viene', 'Lo anunciado para las próximas semanas, por si quieres reservar.'],
      ],
    },
    {
      id: 'herramientas',
      ruta: /^\/herramientas\/?$/,
      pasos: [
        ['header.hta-cabecera', 'Herramientas gratuitas', 'Para escribir, revisar un manuscrito, publicar y preparar actividades de lectura.'],
        ['section.hta-buscador', '¿Qué necesitas hacer?', 'Filtra por tarea o quédate solo con las que funcionan en tu navegador.'],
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
        ['section.community-hero', 'La comunidad lectora', 'Novedades de libros y lecturas compartidas en WhatsApp, Telegram o Discord, gratis.'],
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
  // En el móvil la ficha de un libro nunca se tapa sola: casi todo el mundo llega de Google por primera vez y ni el
  // aviso ni la guía pueden caer encima del botón de compra (David, 26/12). Queda el botón «?».
  const fichaEnMovil = () => zona.id === 'ficha' && matchMedia('(max-width: 900px)').matches;
  const noOfrecer = () => {
    if (fichaEnMovil()) return true;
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
  const primeroVisible = (selector) => [...document.querySelectorAll(selector)].find(visible);
  // Lo que un paso despliega para enseñarlo (un grupo del menú, un filtro) se recoge al pasar a otro o al cerrar.
  const desplegados = new Map();
  let cajon = null; // el de los filtros en el móvil: abierto mientras se explican uno a uno
  const recoger = (paso) => {
    desplegados.forEach((pliega, elemento) => {
      if (elemento === paso?.element) return;
      desplegados.delete(elemento);
      pliega();
    });
    if (!paso?.detalle) { cajon?.close(); cajon = null; }
  };
  const pasoMenu = (abridor, selector, popover) => {
    const paso = { popover };
    const abierto = () => abridor.getAttribute('aria-expanded') === 'true';
    paso.element = () => {
      if (!abierto()) abridor.click();
      desplegados.set(paso.element, () => { if (abierto()) abridor.click(); });
      return primeroVisible(selector) || abridor;
    };
    return paso;
  };
  const pasosVisibles = () => zona.pasos.flatMap(([selector, title, description, extra]) => {
    const el = primeroVisible(extra?.abre || selector);
    if (!el) return [];
    if (extra?.abre) return [pasoMenu(el, selector, { title, description })];
    return [{ element: el, popover: { title, description }, mas: extra?.mas }];
  });
  // Filtro a filtro: cada uno se abre en su paso. En el móvil están en un cajón modal: Driver.js se muda dentro de él y el globo sigue respondiendo.
  const pasosDetalle = ({ element, mas }) => mas.flatMap(([selector, title, description]) => {
    const filtro = document.querySelector(selector);
    if (!filtro || filtro.hidden) return [];
    const paso = { popover: { title, description }, detalle: true };
    paso.element = () => {
      const panel = filtro.closest('dialog');
      if (panel && !panel.open) { cajon = panel; panel.showModal(); }
      if (!visible(filtro)) return element;
      if (!filtro.open) {
        filtro.open = true;
        desplegados.set(paso.element, () => { filtro.open = false; });
      }
      return filtro;
    };
    return [paso];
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
    document.documentElement.removeAttribute('data-guia-aviso');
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

  // Guía y ventana modal nunca a la vez: Driver.js quita los clics a todo lo que no es su globo y un <dialog> modal
  // deja inerte el globo, así que no respondía ningún botón y en el móvil no hay Escape (29/12). La marca avisa a las
  // ventanas que se abren solas (newsletter-popup.js); si aun así se abre una, la guía se quita sola (salvo el cajón de filtros, que lo abre ella).
  const hayModal = () => [...document.querySelectorAll('dialog:modal')].some((ventana) => ventana !== cajon);
  const vigiaModal = new MutationObserver(() => { if (activa && hayModal()) activa.destroy(); });
  const marcarAbierta = (abierta) => {
    document.documentElement.toggleAttribute('data-guia-abierta', abierta);
    if (abierta) vigiaModal.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['open'] });
    else vigiaModal.disconnect();
  };

  async function empezar() {
    if (activa || abriendo || hayModal() || pasosVisibles().length < 2) return;
    // El foco se toma antes de quitar el aviso: si estaba en él, se perdería al quitarlo.
    const foco = document.activeElement;
    cerrarAviso();
    abriendo = true;
    marcarAbierta(true);
    try {
      await abrir(foco instanceof HTMLElement && foco.isConnected ? foco : null);
    } finally {
      abriendo = false;
      if (!activa) marcarAbierta(false);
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
    if (pasos.length < 2 || hayModal()) return;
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
      onHighlightStarted: (_el, paso) => recoger(paso), // recibe una copia del paso: se reconoce por su elemento
      // Debajo de Anterior y Siguiente, las dos salidas: cerrar (se volverá a ofrecer otro día) y no volver a mostrarla
      // en toda la web. Antes solo estaba la segunda y para dejarla a medias había que acertar con la × (David, 01/01).
      onPopoverRender: (popover, { driver: d }) => {
        const crear = (clase, texto, alPulsar) => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = clase;
          b.textContent = texto;
          b.addEventListener('click', alPulsar);
          return b;
        };
        const i = d.getActiveIndex();
        const paso = pasos[i];
        // Tocar el globo no es tocar fuera del menú: sin esto, el grupo que se está explicando se cerraba.
        popover.wrapper.addEventListener('pointerdown', (e) => e.stopPropagation());
        if (paso?.mas && !pasos.some((p) => p.detalle)) {
          popover.footer.before(crear('dp-guia-mas', 'Explícame filtro a filtro', () => {
            const detalle = pasosDetalle(paso);
            if (!detalle.length) return;
            pasos.splice(i + 1, 0, ...detalle); // Driver.js lee esta misma lista en cada paso
            d.moveNext();
          }));
        } else if (paso?.detalle && pasos[i + 1]?.detalle) {
          const despues = pasos.findIndex((p, n) => n > i && !p.detalle);
          if (despues > 0) popover.footer.before(crear('dp-guia-mas', 'Saltar los filtros', () => d.moveTo(despues)));
        }
        const salir = document.createElement('div');
        salir.className = 'dp-guia-salir';
        salir.append(
          crear('dp-guia-cerrar', 'Cerrar', () => d.destroy()),
          crear('dp-guia-nunca', 'No volver a mostrar', () => {
            guardar({ todo: 'no' });
            if (boton) boton.hidden = true;
            d.destroy();
          }),
        );
        popover.wrapper.append(salir);
      },
      onDestroyed: () => {
        activa = null;
        recoger();
        marcarAbierta(false);
        if (leer().todo === 'no') boton?.remove();
        else if (completa && !cierrePorCorte) guardar({ [zona.id]: 'visto' });
        else aplazarEnSesion();
        // main no siempre es enfocable: si el foco anterior ya no está, vuelve al botón de la guía.
        const destino = previo && previo.isConnected && visible(previo) ? previo : boton;
        if (!hayModal()) destino?.focus?.({ preventScroll: true }); // con una ventana modal abierta el foco es suyo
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
  const puedeOfrecer = () => !yaBusca() && !aviso && !activa && !abriendo && !hayModal() && !noOfrecer() && pasosVisibles().length >= 2;
  // Nunca aparece mientras se usa la página: salía bajo el cursor entre pointerdown y pointerup y el clic de una
  // casilla de filtros acababa en <body> (la casilla no se marcaba, 20/12). Espera a 2,5 s sin tocar ni desplazar.
  let ultimoUso = 0;
  'pointerdown pointerup keydown wheel touchstart scroll'.split(' ').forEach((t) => addEventListener(t, () => { ultimoUso = Date.now(); }, { capture: true, passive: true }));
  // Tampoco mientras una lista busca o carga: tapaba los resultados que se estaban esperando (31/12).
  const enUso = () => Date.now() - ultimoUso < 2500 || !!document.querySelector('main [aria-busy="true"], main [data-catalogue-painting]');
  // Quien ya busca o filtra sabe usar la página: la guía le taparía lo que ha pedido. Le queda el botón «?».
  const yaBusca = () => location.hash.includes('=') || !!document.querySelector('main [data-facet]:checked')
    || [...document.querySelectorAll('main input[type="search"]')].some((i) => i.value.trim());
  let ofreciendo = false;
  async function ofrecer() {
    if (ofreciendo || !puedeOfrecer()) return;
    if (enUso()) { setTimeout(() => { void ofrecer(); }, 1500); return; }
    // Sin su CSS el aviso no es fijo: medirlo antes daría una caja falsa y luego taparía el foco sin enterarse.
    ofreciendo = true;
    try {
      await enlazarCss(GUIA_CSS);
    } finally {
      ofreciendo = false;
    }
    if (!puedeOfrecer()) return;
    if (enUso()) { setTimeout(() => { void ofrecer(); }, 1500); return; }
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
    // El CSS aparta lo que el aviso taparía con esta marca: un :has() en body recalcula la página entera a cada cambio.
    document.documentElement.setAttribute('data-guia-aviso', document.querySelector('.catalogue-layout') ? 'catalogo' : '');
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

  // Primera visita a la web: sin nada guardado (ni zonas vistas, ni «no volver a ofrecer», ni ya abierta sola).
  // La guía se abre sola una vez; después, en cada zona nueva, vuelve el aviso discreto.
  const primeraVisita = () => zona.id !== 'general' && !navigator.webdriver && Object.keys(leer()).length === 0;

  function iniciar() {
    enlazarPie();
    addEventListener('hashchange', () => { if (pedidaPorEnlace()) lanzar(); });
    if (pedidaPorEnlace()) {
      lanzar();
      return;
    }
    // El botón no estorba: se pone en cuanto la página está cargada.
    // Con la lista aún cargando no hay pasos que enseñar: se vuelve a intentar, o el botón no salía nunca.
    const intentarBoton = async (quedan) => {
      await ponerBoton();
      if (!boton && quedan && zona.id !== 'general') setTimeout(() => { void intentarBoton(quedan - 1); }, 3000);
    };
    if (leer().todo !== 'no') setTimeout(() => { void intentarBoton(8); }, 1500);
    if (noOfrecer()) return;
    // Primero el contenido y los avisos propios de la página; la guía, después y sin estorbar. Sin tope de
    // espera: si el banner de analítica sigue abierto, se ofrece en cuanto se cierre.
    const probar = () => {
      if (noOfrecer() || yaBusca()) return;
      if (hayOtroAviso() || enUso()) {
        setTimeout(probar, 2000);
        return;
      }
      if (primeraVisita()) {
        guardar({ primera: 'hecha' });
        lanzar();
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
