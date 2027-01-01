/* PR95 V4 — persistent local navigation + editorial media placeholders.
   Progressive enhancement: every destination remains a real static URL and
   the global Explore/footer continue to work if JavaScript is unavailable. */
(() => {
  'use strict';

  const root = document.documentElement;
  if (!root.classList.contains('v1')) return;

  const MEMORIA_EXTERNAL_URL = 'https://www.diversidadliteraria.com/la-memoria-de-las-tierras-del-norte';
  const MEMORIA_INTERNAL_URL = '/libros/#memoria-tierras-norte';

  const normalise = (value) => {
    const url = new URL(value, location.origin);
    // URL pública (scripts/rutas_publicas.py): con o sin la extensión es la misma página; los directorios
    // llegan con barra final porque Workers redirige /cuaderno → /cuaderno/.
    return url.pathname.replace(/\/index\.html$/i, '/').replace(/\.html$/i, '');
  };

  const currentPath = normalise(location.pathname);

  /* Mirrors data/navigation.json localNavSets, with labels chosen for the
     compact visual strip. The canonical registry remains the source of truth
     for destinations; this runtime layer only makes those existing routes
     persist visually after navigation. */
  const contexts = [
    {
      key: 'manecillas', label: 'Manecillas', home: '/las-manecillas-del-recuerdo/',
      matches: (path) => path.startsWith('/las-manecillas-del-recuerdo/'),
      links: [
        ['/libros/', '← Obras'],
        ['/las-manecillas-del-recuerdo/', 'La novela'],
        ['/las-manecillas-del-recuerdo/kindle/', 'Kindle'],
        ['/las-manecillas-del-recuerdo/fragmentos/', 'Fragmentos'],
        ['/prensa#ficha-manecillas', 'Ficha de prensa']
      ]
    },
    {
      key: 'samuel', label: 'Samuel entre mundos', home: '/libros/samuel-entre-mundos/',
      matches: (path) => path.startsWith('/libros/samuel-entre-mundos/') || path === '/fragmento/' || path.startsWith('/universo/noveris/') || path.startsWith('/clubes-de-lectura/samuel-entre-mundos/'),
      links: [
        ['/libros/', '← Obras'],
        ['/libros/samuel-entre-mundos/', 'El libro'],
        ['/fragmento/', 'Capítulo 1'],
        ['/universo/noveris/', 'Noveris'],
        ['/clubes-de-lectura/samuel-entre-mundos/', 'Club de lectura'],
        ['/clubes-de-lectura/samuel-entre-mundos/guia-imprimible/', 'Guía imprimible']
      ]
    },
    {
      key: 'obras', label: 'Obras', home: '/libros/',
      matches: (path) => path === '/libros/',
      links: [
        ['/libros/', 'Todas las obras'],
        ['/las-manecillas-del-recuerdo/', 'Las manecillas del recuerdo'],
        ['/libros/samuel-entre-mundos/', 'Samuel entre mundos'],
        ['/libros/#memoria-tierras-norte', 'La memoria de las tierras del norte']
      ]
    },
    {
      key: 'cuaderno', label: 'Cuaderno', home: '/cuaderno/',
      matches: (path) => path.startsWith('/cuaderno/'),
      links: [
        ['/autor', '← Autor'],
        ['/cuaderno/', 'Archivo']
      ]
    },
    /* `key` es el id del sistema visual (CSS data-editorial-context), no la
       sección del menú: «Libros recomendados» conserva el de cuaderno y el
       directorio editorial el de herramientas para no perder estilos. */
    {
      key: 'cuaderno', label: 'Libros recomendados', home: '/recomendaciones/',
      matches: (path) => path.startsWith('/recomendaciones/') || path.startsWith('/atlas-literario/'),
      links: [
        ['/recomendaciones/', 'Catálogo'],
        ['/recomendaciones/autores/', 'Autores'],
        ['/recomendaciones/editoriales/', 'Editoriales'],
        ['/atlas-literario/', 'Atlas literario']
      ]
    },
    {
      key: 'herramientas', label: 'Libros recomendados', home: '/recomendaciones/',
      matches: (path) => path.startsWith('/editoriales/'),
      links: [
        ['/recomendaciones/', 'Catálogo'],
        ['/recomendaciones/autores/', 'Autores'],
        ['/recomendaciones/editoriales/', 'Editoriales'],
        ['/atlas-literario/', 'Atlas literario']
      ]
    },
    {
      key: 'herramientas', label: 'Herramientas', home: '/herramientas/',
      matches: (path) => path.startsWith('/herramientas/') || path.startsWith('/convocatorias-escritores/') || path === '/clubes-de-lectura/preparar-sesion/' || path === '/recursos/ficha-historia-objeto-heredado/',
      links: [
        ['/herramientas/', 'Todas las herramientas'],
        ['/herramientas/manuscrito/', 'Manuscrito'],
        ['/herramientas/dialogo/', 'Diálogo'],
        ['/herramientas/repeticiones/', 'Repeticiones'],
        ['/herramientas/metadatos-libro/', 'Publicar y promocionar'],
        ['/herramientas/piktochart/', 'Piktochart'],
        ['/convocatorias-escritores/', 'Concursos']
      ]
    },
    {
      key: 'herramientas', label: 'Editoriales', home: '/editoriales/',
      matches: (path) => path.startsWith('/metodologia-editorial/'),
      links: [
        ['/editoriales/', 'Editoriales'],
        ['/metodologia-editorial/', 'Metodología']
      ]
    },
    {
      key: 'autor', label: 'Autor', home: '/autor',
      matches: (path) => path === '/autor' || path === '/premios' || path === '/al-otro-lado/' || path.startsWith('/lectores-beta/'),
      links: [
        ['/autor', 'Autor'],
        ['/premios', 'Premios'],
        ['/eventos', 'Eventos'],
        ['/cuaderno/', 'Cuaderno'],
        ['/lectores-beta/', 'Lectores beta']
      ]
    },
    {
      key: 'prensa', label: 'Prensa y agenda', home: '/prensa',
      matches: (path) => path === '/prensa' || path === '/eventos' || path === '/ferias',
      links: [
        ['/prensa', 'Prensa'],
        ['/eventos', 'Eventos'],
        ['/ferias', 'Ferias'],
        ['/premios', 'Premios']
      ]
    }
  ];

  function buildContextNav() {
    if (root.dataset.lrbHome === 'true') return;
    const existing = document.querySelector('.section-context');
    if (existing) {
      revealActiveContextLink(existing.querySelector('.section-context__links'));
      return;
    }
    const context = contexts.find((item) => item.matches(currentPath));
    if (!context) return;

    root.dataset.editorialContext = context.key;
    const header = document.querySelector('.site-header');
    if (!header) return;

    const nav = document.createElement('nav');
    nav.className = 'section-context';
    nav.setAttribute('aria-label', `Navegación de ${context.label}`);
    nav.dataset.editorialContextNav = context.key;

    const inner = document.createElement('div');
    inner.className = 'section-context__inner';

    const title = document.createElement('a');
    title.className = 'section-context__title';
    title.href = context.home;
    title.textContent = context.label;

    const links = document.createElement('div');
    links.className = 'section-context__links';
    // At most one link is ever "current": an exact match always wins over a
    // family/prefix match, and among family matches only the longest (most
    // specific) prefix qualifies. Scoring every link independently used to
    // let an exact match ("El libro") and its own ancestor family link
    // ("← Obras") both claim aria-current="page" on the same page.
    // Mirrors FAMILY_ALIASES in scripts/build-section-context-nav.py: desde
    // el 09/12 «Editoriales» lleva a las fichas de sellos del catálogo y el
    // directorio antiguo (/editoriales/) sigue marcándolo.
    const familyAliases = {
      '/recomendaciones/editoriales/': ['/editoriales/'],
      '/recomendaciones/autores/': ['traductores', 'ilustradores', 'narradores', 'actores', 'directores', 'musicos', 'premios', 'entrevistas'].map((x) => `/recomendaciones/${x}/`)
    };
    const scored = context.links.map(([href, label]) => {
      const linkPath = normalise(href);
      const exact = currentPath === linkPath;
      const matched = [linkPath, ...(familyAliases[linkPath] || [])]
        .filter((prefix) => prefix.endsWith('/') && prefix !== '/' && currentPath.startsWith(prefix));
      const familyMatch = !exact && matched.length > 0;
      const depth = matched.length ? Math.max(...matched.map((prefix) => prefix.length)) : linkPath.length;
      return { href, label, linkPath, exact, familyMatch, depth };
    });
    const exactMatch = scored.find((item) => item.exact);
    const bestFamilyMatch = !exactMatch && scored
      .filter((item) => item.familyMatch)
      .sort((a, b) => b.depth - a.depth)[0];
    const currentItem = exactMatch || bestFamilyMatch || null;
    scored.forEach((item) => {
      const link = document.createElement('a');
      link.href = item.href;
      link.textContent = item.label;
      if (item === currentItem) link.setAttribute('aria-current', 'page');
      links.append(link);
    });

    inner.append(title, links);
    nav.append(inner);
    header.insertAdjacentElement('afterend', nav);

    revealActiveContextLink(links);
  }

  /* Desplegables de «Catálogo» y «Autores» (David, 27/12). Los enlaces salen de recomendaciones/menu.json, que se genera
     con la web y solo trae páginas que existen: en el HTML serían 3 KB en cada una de las 70.000 páginas. El hueco de la
     flecha lo reserva la hoja de estilos, así que la barra no se mueve. Con ratón se abre al pasar; con el dedo o el
     teclado, con la flecha. El panel cuelga de la barra y no de la fila, que se desplaza y lo cortaría. */
  function buildLibraryMenus() {
    const nav = document.querySelector('.section-context');
    const links = nav?.querySelector('.section-context__links');
    if (!links?.querySelector('a[href="/recomendaciones/"]')) return;
    fetch('/recomendaciones/menu.json').then((r) => (r.ok ? r.json() : null)).then((menus) => {
      if (!menus) return;
      const canHover = matchMedia('(hover:hover) and (pointer:fine)');
      let open = null;
      let timer = 0;
      const close = (focus) => {
        clearTimeout(timer);
        if (!open) return;
        open.panel.hidden = true;
        open.button.setAttribute('aria-expanded', 'false');
        if (focus) open.button.focus();
        open = null;
      };
      const place = (item) => {
        const bar = nav.getBoundingClientRect();
        const left = item.link.getBoundingClientRect().left - bar.left;
        item.panel.style.left = `${Math.max(0, Math.min(left, bar.width - item.panel.offsetWidth))}px`;
      };
      const show = (item) => {
        clearTimeout(timer);
        if (open === item) return;
        close();
        item.panel.hidden = false;
        item.button.setAttribute('aria-expanded', 'true');
        place(item);
        open = item;
      };
      // Al girar la pantalla con el panel abierto, la posición vieja lo sacaría por la derecha y ensancharía la página.
      new ResizeObserver(() => { if (open) place(open); }).observe(nav);
      Object.entries(menus).forEach(([href, groups], index) => {
        const link = links.querySelector(`a[href="${href}"]`);
        if (!link || !groups.length) return;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'section-context__toggle';
        button.setAttribute('aria-expanded', 'false');
        button.setAttribute('aria-controls', `section-menu-${index}`);
        button.setAttribute('aria-label', `Ver opciones de ${link.textContent}`);
        const panel = document.createElement('div');
        panel.className = 'section-context__panel';
        panel.id = `section-menu-${index}`;
        panel.hidden = true;
        groups.forEach((group) => {
          const box = document.createElement('div');
          const title = document.createElement('p');
          title.textContent = group.titulo;
          const list = document.createElement('ul');
          group.enlaces.forEach(([label, url]) => {
            const item = document.createElement('li');
            const a = document.createElement('a');
            a.href = url;
            a.textContent = label;
            if (url === currentPath) a.setAttribute('aria-current', 'page');
            item.append(a);
            list.append(item);
          });
          if (group.enlaces.length > 7) list.className = 'is-wide';
          box.append(title, list);
          panel.append(box);
        });
        const item = { link, button, panel };
        link.after(button);
        nav.append(panel);
        button.addEventListener('click', () => (open === item && !item.hovered ? close() : (item.hovered = false, show(item))));
        // El panel va detrás de toda la fila: con el tabulador se entra en él desde su flecha y se vuelve a ella.
        button.addEventListener('keydown', (event) => {
          if (event.key !== 'Tab' || event.shiftKey || open !== item) return;
          event.preventDefault();
          panel.querySelector('a').focus();
        });
        panel.addEventListener('keydown', (event) => {
          if (event.key !== 'Tab') return;
          const all = panel.querySelectorAll('a');
          if (document.activeElement !== all[event.shiftKey ? 0 : all.length - 1]) return;
          event.preventDefault();
          const next = event.shiftKey ? button : button.nextElementSibling;
          close();
          (next || button).focus();
        });
        [link, button, panel].forEach((node) => {
          node.addEventListener('pointerenter', (event) => {
            if (event.pointerType !== 'mouse' || !canHover.matches) return;
            clearTimeout(timer);
            timer = setTimeout(() => { item.hovered = open !== item || item.hovered; show(item); }, open ? 0 : 120);
          });
          node.addEventListener('pointerleave', (event) => {
            if (event.pointerType !== 'mouse' || !canHover.matches) return;
            clearTimeout(timer);
            timer = setTimeout(() => close(), 220);
          });
        });
      });
      document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && open) close(nav.contains(document.activeElement)); });
      nav.addEventListener('focusout', (event) => { if (open && event.relatedTarget && !nav.contains(event.relatedTarget)) close(); });
      document.addEventListener('pointerdown', (event) => { if (open && !nav.contains(event.target)) close(); });
      nav.addEventListener('click', (event) => { if (event.target.closest('.section-context__panel a')) close(); });
      links.addEventListener('scroll', () => close(), { passive: true });
    }).catch(() => {});
  }

  // Deja a la vista el enlace actual dentro de la fila desplazable de la barra
  // de sección. Antes solo se hacía cuando el JS creaba la barra; las ~440
  // páginas con la barra pre-renderizada (build-section-context-nav.py) nunca
  // lo hacían, y en tablet/móvil el elemento actual podía quedar fuera.
  function revealActiveContextLink(links) {
    const active = links?.querySelector('[aria-current="page"]');
    if (!active) return;
    requestAnimationFrame(() => {
      // Element.scrollIntoView() here (even with block/inline:'nearest') was
      // shifting Chromium's sequential focus-navigation starting point to
      // this link on page load, so the very first real Tab press landed on
      // it instead of the skip-link -- a serious a11y regression. Adjusting
      // the strip's own scrollLeft directly reveals the active item in its
      // horizontally-scrollable row without touching document-level scroll
      // or focus navigation at all.
      if (links.scrollWidth <= links.clientWidth) return;
      const box = active.getBoundingClientRect();
      const view = links.getBoundingClientRect();
      if (box.left < view.left) links.scrollLeft -= view.left - box.left;
      else if (box.right > view.right) links.scrollLeft += box.right - view.right;
    });
  }

  /* Lectores beta ya no se inyecta aquí: Explorar y la barra de la home lo
     reciben estático desde data/navigation.json (exploreExtras) vía
     scripts/build-site-shell.py, con la misma forma que los demás territorios
     y también sin JavaScript. */

  function normalizeMemoriaLinks(scope = document) {
    scope.querySelectorAll?.(`a[href="${MEMORIA_EXTERNAL_URL}"]`).forEach((link) => {
      if (link.hasAttribute('data-memoria-official-source')) return;
      link.href = MEMORIA_INTERNAL_URL;
      link.removeAttribute('target');
      const rel = (link.getAttribute('rel') || '').split(/\s+/).filter(Boolean)
        .filter((token) => !['noopener', 'noreferrer', 'sponsored', 'nofollow'].includes(token));
      if (rel.length) link.setAttribute('rel', rel.join(' '));
      else link.removeAttribute('rel');
    });
  }

  function prepareMediaSlots() {
    if (root.dataset.lrbHome !== 'true') return;
    const observer = new MutationObserver((mutations) => {
      for (const mutation of mutations) {
        for (const node of mutation.addedNodes) {
          if (!(node instanceof Element)) continue;
          normalizeMemoriaLinks(node);
        }
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });
    setTimeout(() => observer.disconnect(), 6000);
  }

  /* Pie «Anterior · Índice · Siguiente» al final de las fichas hermanas
     (editoriales, libros, autores, herramientas, Cuaderno, Atlas). El orden
     sale de recomendaciones/page-order/NNN.js (scripts/build-page-order.py; un trozo por ficha); si la
     ficha aún no figura allí o el script falla, simplemente no se pinta. Va al
     final de <main>, fuera de la primera pantalla, así que no mueve el diseño. */
  function buildSiblingPager() {
    const main = document.querySelector('main');
    if (!main || root.dataset.lrbHome === 'true' || main.querySelector('.sibling-pager')) return;
    const here = currentPath;
    if (!/^\/(editoriales|recomendaciones|herramientas|cuaderno|atlas-literario)\/./.test(here)) return;
    /* La ficha de un libro ya enseña la saga en orden y varios carruseles: el anterior y el siguiente por orden
       alfabético no le decían nada a nadie (David, 26/12). */
    if (here.startsWith('/recomendaciones/libros/')) return;
    const render = () => {
      const part = window.DP_PAGE_ORDER_PART;
      const entry = part && part.e && part.e[here];
      if (!entry || main.querySelector('.sibling-pager')) return;
      const family = part.f[entry[0]];
      if (!family || !here.startsWith(family[0])) return;
      const nav = document.createElement('nav');
      nav.className = 'sibling-pager';
      nav.setAttribute('aria-label', `Seguir navegando: ${family[2]}`);
      const cell = (href, title, rel, caption) => {
        const holder = document.createElement(href ? 'a' : 'span');
        holder.className = `sibling-pager__link sibling-pager__link--${rel}`;
        if (!href) return holder;
        holder.href = href;
        holder.rel = rel;
        const small = document.createElement('small');
        small.textContent = caption;
        const strong = document.createElement('strong');
        strong.textContent = title;
        holder.append(small, strong);
        return holder;
      };
      const hub = document.createElement('a');
      hub.className = 'sibling-pager__hub';
      hub.href = family[1];
      const hubLabel = document.createElement('strong');
      hubLabel.textContent = family[2];
      const count = document.createElement('small');
      // Miles con punto, como el resto del sitio («8.370 de 26.125», no «8370 de 26125»).
      const miles = (n) => String(n).split('').map((c, i, a) => (i && (a.length - i) % 3 === 0 ? '.' : '') + c).join('');
      count.textContent = `${miles(entry[1] + 1)} de ${miles(family[3])}`;
      hub.append(hubLabel, count);
      nav.append(
        cell(entry[2], entry[3], 'prev', '← Anterior'),
        hub,
        cell(entry[4], entry[5], 'next', 'Siguiente →')
      );
      main.append(nav);
    };
    /* Cada ficha descarga solo su trozo (1 de 512, por hash de la ruta: FNV-1a sobre unidades UTF-16,
       igual que bucket_of() en scripts/build-page-order.py). */
    let hash = 2166136261;
    for (let i = 0; i < here.length; i += 1) hash = Math.imul(hash ^ here.charCodeAt(i), 16777619) >>> 0;
    const script = document.createElement('script');
    script.src = `/recomendaciones/page-order/${String(hash % 512).padStart(3, '0')}.js`;
    script.async = true;
    script.addEventListener('load', render, { once: true });
    document.head.append(script);
  }

  function init() {
    normalizeMemoriaLinks();
    buildContextNav();
  buildLibraryMenus();
    buildSiblingPager();
    prepareMediaSlots();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
