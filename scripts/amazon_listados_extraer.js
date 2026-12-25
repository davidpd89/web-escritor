// Extractor de una página de resultados /s de amazon.es (scripts/amazon_listados.py la evalúa tras cargarla, sin scroll).
// Cada tarjeta ya trae sin abrir la ficha: ASIN, título, autores con su /e/ID, fecha, formatos con su ASIN, precio y
// PVP, valoración con su número de opiniones, el distintivo («Más vendido» y en qué categoría) y la imagen.
// También los departamentos del panel de filtros (para partir un trozo que no cabe en 400 páginas) y la paginación.
// Un solo sitio para los selectores: si Amazon cambia la maqueta, se cambia aquí.
(() => {
  const T = s => (s || '').replace(/[\u200e\u200f\u00a0]/g, ' ').replace(/\s+/g, ' ').trim();
  const q = s => document.querySelector(s);
  const asinDe = href => ((href || '').match(/\/dp\/([A-Z0-9]{10})/) || [])[1] || null;
  const tarjetas = [...document.querySelectorAll('[data-component-type="s-search-result"][data-asin]')].map(t => {
    const texto = T(t.innerText);
    const patrocinado = !!t.querySelector('.puis-sponsored-label-text, .s-sponsored-label-text') || /^Patrocinado\b/.test(texto);
    // Firma entera, «de A, B y C | fecha»: con enlace a su página (/e/ID) o sin él. Hasta el 25/12/2026 solo se
    // guardaban los enlazados y más de la mitad de los próximos libros que faltaban estaban sin autor.
    const autores = [];
    const firma = [...t.querySelectorAll('[data-cy="title-recipe"] .a-color-secondary .a-row')].find(r => /^(de|por)\s/.test(T(r.innerText)));
    for (const e of firma ? firma.children : t.querySelectorAll('a[href*="/e/"], a[href*="field-author="]')) {
      const nombre = T(e.innerText).replace(/^[,\s]+|[,\s]+$/g, '');
      if (nombre === '|') break;  // detrás va la fecha
      if (!nombre || /^(de|por|y|e|et ál\.?|&)$/i.test(nombre)) continue;
      const id = ((e.getAttribute('href') || e.querySelector('a')?.getAttribute('href') || '').match(/\/e\/(B[0-9A-Z]{9})/) || [])[1] || null;
      if (!autores.some(x => x.nombre === nombre)) autores.push({ nombre, id });
    }
    // Formatos: los enlaces de la tarjeta agrupados por el ASIN al que llevan; el texto del grupo trae nombre y precios.
    const grupos = new Map();
    t.querySelectorAll('a[href*="/dp/"]').forEach(a => {
      const asin = asinDe(a.getAttribute('href'));
      if (asin) grupos.set(asin, [...(grupos.get(asin) || []), T(a.innerText)].filter(Boolean));
    });
    // Kindle Unlimited y la prueba de Audible salen a «0,00 €»: el precio es el de compra, que va aparte.
    const compraKindle = (texto.match(/\bO (\d{1,3}(?:\.\d{3})*,\d{2})\s*€ por la compra/) || [])[1] || null;
    const formatos = [...grupos].map(([asin, textos]) => {
      const junto = textos.join(' | ');
      const precios = [...junto.matchAll(/(\d{1,3}(?:\.\d{3})*,\d{2})\s*€/g)].map(m => m[1]);
      const kindle = /Kindle/.test(junto), audio = /^Audiolibro|\| Audiolibro/.test(junto);
      const suscripcion = precios[0] === '0,00';
      const precio = (suscripcion ? (kindle ? compraKindle : precios.find(p => p !== '0,00')) : precios[0]) || null;
      const pvp = (junto.match(/(?:Recomendado|PVP[^:]*):\s*(\d{1,3}(?:\.\d{3})*,\d{2})\s*€/) || [])[1] || null;
      const nombre = textos.find(x => /^(Tapa|Versión Kindle|Kindle|Audiolibro|Libro de bolsillo|Rústica|Encuadernación|Cartoné|Libro de cartón|Espiral|CD|MP3|Edición)/i.test(x)) || null;
      // Audiolibro: el precio tachado no lleva rótulo («13,29 € 18,99 €»).
      const tachado = audio && !suscripcion ? precios.find(p => Number(p.replace(/\./g, '').replace(',', '.')) > Number((precio || '0').replace(/\./g, '').replace(',', '.'))) || null : null;
      return { asin, nombre: nombre ? nombre.replace(/,$/, '') : null, precio, pvp, suscripcion, tachado };
    });
    const img = t.querySelector('img.s-image');
    const estrellas = t.querySelector('[aria-label*="de 5 estrellas"], .a-icon-alt');
    const insignia = t.querySelector('.rio-badge-label, .a-badge-text');
    return {
      asin: t.getAttribute('data-asin'), patrocinado,
      titulo: T(t.querySelector('h2')?.innerText) || null,
      autores,
      fecha: (texto.match(/\b(\d{1,2} de [a-zé]+ de \d{4})\b/i) || [])[1] || null,
      formatos,
      valoracion: (T(estrellas?.getAttribute('aria-label') || estrellas?.innerText).match(/(\d,\d) de 5/) || [])[1] || null,
      // «(497)», «(1,2 mil)»: cuántas opiniones; el número lo pasa amazon_listados.py.
      opiniones: (texto.match(/\d,\d\s*(?:de 5 estrellas)?\s*\(?\s*(\d[\d.,]*(?:\s*mil)?)\s*\)/) || [])[1] || null,
      // Distintivo de la esquina («Más vendido», «Elección de Amazon»…), tal cual; su tipo sale de la clase
      // rio-badge-style-BEST_SELLER y la categoría en la que lo es («en Misterio violento») va oculta al lado.
      insignia: T(insignia?.textContent) || ((texto.match(/^(Más vendido|Elección de Amazon|Novedad)\b/) || [])[1] || null),
      insignia_tipo: ((insignia?.className || '').match(/rio-badge-style-([A-Z_]+)/) || [])[1] || null,
      insignia_en: T(t.querySelector('.rio-badge-supplementary-text')?.textContent).replace(/^en\s+/, '') || null,
      // «Edad sugerida por los clientes: De 2 a 4 años» o «Edades: 11 años o más, según los editores», tal cual.
      edad: T(t.querySelector('[data-cy="product-details-recipe"]')?.innerText).match(/Edad[^:]*:\s*.+/)?.[0] || null,
      // «Más opciones de compra 20,66 €(12+ ofertas usadas y nuevas)»: desde cuánto y cuántas.
      otras_ofertas: (texto.match(/Más opciones de compra\s*(\d{1,3}(?:\.\d{3})*,\d{2}\s*€\s*\(\d+\+? ofertas?[^)]*\))/) || [])[1] || null,
      opciones: (texto.match(/Opciones:\s*([^|]*?formatos?)/) || [])[1] || null,
      imagen: ((img?.getAttribute('src') || '').match(/\/images\/I\/([^._]+)/) || [])[1] || null,
    };
  });
  const departamentos = [...document.querySelectorAll('#departments a[href], #filter-n a[href]')].map(a => {
    const rh = decodeURIComponent((new URL(a.href, location.href)).searchParams.get('rh') || '');
    // solo los segmentos «n:» del rh: «p_n_feature_browse-bin:<id>» es el filtro de idioma, no un departamento
    const nodos = [...rh.matchAll(/(?:^|,)n:(\d+)/g)].map(m => m[1]);
    return { nombre: T(a.innerText), nodo: nodos[nodos.length - 1] || null };
  }).filter((d, i, all) => d.nodo && d.nombre && all.findIndex(x => x.nodo === d.nodo) === i);
  const numeros = [...document.querySelectorAll('.s-pagination-strip .s-pagination-item')].map(e => Number(T(e.innerText))).filter(n => n > 0);
  return JSON.stringify({
    url: location.href,
    captcha: !!q('form[action*="validateCaptcha"], #captchacharacters'),
    sin_resultados: !tarjetas.length && /no hay resultados|no se han encontrado/i.test(T(document.body?.innerText).slice(0, 4000)),
    resumen: T(q('[data-component-type="s-result-info-bar"] h1, .s-desktop-toolbar')?.innerText).slice(0, 160),
    pagina: Number(T(q('.s-pagination-selected')?.innerText)) || 1,
    ultima_pagina: numeros.length ? Math.max(...numeros) : 1,
    siguiente: !!q('a.s-pagination-next:not(.s-pagination-disabled)'),
    tarjetas, departamentos,
  });
})()
