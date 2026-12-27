// Extractor de la ficha /dp/ de amazon.es en el navegador (scripts/amazon_edge.py lo evalúa tras cargar la página).
// Devuelve un JSON con lo que se lee del DOM ya pintado: formatos del selector con su ASIN y precio, todos los
// detalles, clasificación en los más vendidos por categoría, migas, precio de compra de Audible, firma con papeles,
// tarjeta de autor, biografía de la editorial, disponibilidad y carruseles con sus ASIN. Qué se hace con cada dato:
// reading_amazon_market.CAMPOS_FICHA (lo que no tiene destino ahí lo avisa la auditoría como «campo nuevo»).
// Un solo sitio para los selectores: si Amazon cambia la maqueta, se cambia aquí.
(() => {
  const T = s => (s || '').replace(/[\u200e\u200f\u00a0]/g, ' ').replace(/\s+/g, ' ').trim();
  const q = s => document.querySelector(s);
  const formatos = [...document.querySelectorAll('#inline-twister-row-media_format li[data-asin], #tmmSwatches li')].map(li => {
    const asin = li.getAttribute('data-asin') || (li.querySelector('a[href*="/dp/"]')?.getAttribute('href') || '').match(/\/dp\/([A-Z0-9]{10})/)?.[1] || null;
    const nombre = T(li.querySelector('.swatch-title-text, .slot-title, a span')?.innerText) || T(li.innerText).split(' ')[0];
    const texto = T(li.innerText);
    const precio = T(li.querySelector('.apex-pricetopay-value [aria-hidden="true"], .a-color-price, .slot-price')?.innerText) || null;
    // texto: «1 opción a partir de…», «No disponible»… (reading_amazon_market.ficha_disponibilidad decide quién lo vende).
    return { nombre, asin, precio, socio: /suscripci/i.test(texto), seleccionado: li.getAttribute('data-initiallyselected') === 'true' || /\bselected\b/.test(li.className), texto: texto.slice(0, 240) };
  }).filter(f => f.asin);
  const detalles = {};
  document.querySelectorAll('#detailBullets_feature_div li').forEach(li => {
    const t = T(li.innerText); const m = t.match(/^([^:]{2,60}?)\s*:\s*(.+)$/); if (m && !(m[1] in detalles)) detalles[m[1]] = m[2];
  });
  document.querySelectorAll('[id^="rpi-attribute-"]').forEach(d => {
    const l = T(d.querySelector('.rpi-attribute-label')?.innerText), v = T(d.querySelector('.rpi-attribute-value')?.innerText);
    if (l && v && !(l in detalles)) detalles[l] = v;
  });
  const bloque = [...document.querySelectorAll('#detailBulletsWrapper_feature_div li, #productDetails_detailBullets_sections1 tr')]
    .map(e => T(e.innerText)).find(t => /más vendidos/i.test(t)) || '';
  const mas_vendidos = [...bloque.matchAll(/n\.?º\s*([\d.]+)\s+en\s+(.+?)(?=\s*\(|\s+n\.?º|$)/g)]
    .map(m => ({ puesto: Number(m[1].replace(/\./g, '')), categoria: T(m[2]) }));
  const migasA = [...document.querySelectorAll('#wayfinding-breadcrumbs_feature_div li a')].filter(a => T(a.innerText));
  const migas = migasA.map(a => T(a.innerText));
  // Nodo de cada miga (…/b/?node=902674031): la búsqueda suelta por ISBN (amazon_isbn_sueltos.py) la cuelga del árbol.
  const migas_nodos = migasA.map(a => ((a.getAttribute('href') || '').match(/[?&]node=(\d+)/) || [])[1] || null);
  const pagina = T(document.title);
  // PVP: «Precio recomendado: 20,95 €» del bloque de precio (la ley del libro lo fija; Amazon lo enseña al rebajar).
  // Todos los contenedores, no el primero: querySelector con lista da el primero del documento, que es #corePrice_feature_div
  // y no lleva el PVP (está en #corePriceDisplay_desktop_feature_div). 25/12: 0 PVP en 8.598 fichas, 3.154 con «-5 %».
  const pvp = ([...document.querySelectorAll('#corePriceDisplay_desktop_feature_div, #corePrice_feature_div, #apex_desktop')]
    .map(e => T(e.innerText)).join(' ')
    .match(/Precio recomendado:?\s*([\d.]+,\d{2})\s*€/) || [])[1] || null;
  // Firma: cada nombre con su papel («Autor», «Traductor», «Ilustrador»…) y, si enlaza, el ID de su página de autor.
  const idAutor = href => ((href || '').match(/\/(?:e|stores\/author)\/([A-Z0-9]{10})/) || [])[1] || null;
  const firma = [...document.querySelectorAll('#bylineInfo .author')].map(a => {
    const link = a.querySelector('a');
    return { nombre: T(link?.innerText), rol: T(a.querySelector('.contribution')?.innerText).replace(/[(),]/g, '').trim(), id: idAutor(link?.getAttribute('href')) };
  }).filter(c => c.nombre);
  // Tarjeta «Acerca del autor»: un elemento por autor con su ID, foto y biografía (resumen de su página de autor).
  const tarjeta = q('#moreAboutTheAuthorCard_feature_div');
  const autores_tarjeta = [];
  tarjeta?.querySelectorAll('a[href*="/e/"], a[href*="/stores/author/"]').forEach(a => {
    const id = idAutor(a.getAttribute('href'));
    if (!id || autores_tarjeta.some(x => x.id === id) || !T(a.innerText) || /^Ver más/i.test(T(a.innerText))) return;
    const item = a.closest('li') || a.closest('[class*="carouselElement"]') || tarjeta;
    autores_tarjeta.push({ id, nombre: T(a.innerText), foto: item.querySelector('img[src*="author-media"]')?.getAttribute('src') || null,
      bio: T(item.querySelector('[class*="peekableContent"], .a-cardui-content')?.innerText) || null });
  });
  // «Biografía del autor» del bloque de la editorial: en español y con el texto de la contracubierta.
  const bioEditorial = [...document.querySelectorAll('#editorialReviews_feature_div h3, #editorialReviews_feature_div h4')]
    .find(h => /biograf/i.test(h.innerText));
  // Carruseles: el ASIN de cada libro va entero en data-a-carousel-options (id_list), no solo los seis pintados.
  const carruseles = [...document.querySelectorAll('.a-carousel-container')].map(c => {
    const o = c.getAttribute('data-a-carousel-options') || '';
    const ids = [...o.matchAll(/\\?"id\\?"\s*:\s*\\?"([A-Z0-9]{10})/g)].map(m => m[1]);
    const dom = [...c.querySelectorAll('a[href*="/dp/"]')].map(a => (a.getAttribute('href').match(/\/dp\/([A-Z0-9]{10})/) || [])[1]).filter(Boolean);
    return { titulo: T(c.querySelector('.a-carousel-heading, h2')?.innerText), nombre: (o.match(/"name"\s*:\s*"([^"]+)"/) || [])[1] || '',
      asins: [...new Set(ids.length ? ids : dom)] };
  }).filter(c => c.titulo && c.asins.length);
  // Lo que Amazon pinta al bajar por la página (fase 2 de docs/PROCESO-CARGA-LIBROS.md): solo está si la ficha se leyó
  // entera (amazon_edge.Lector con `entera`). El bloque completo se guarda por libro fuera de git.
  const todos = s => [...document.querySelectorAll(s)];
  const propio = (location.href.match(/\/dp\/([A-Z0-9]{10})/) || [])[1] || null;
  const asinDe = href => ((href || '').match(/\/dp\/([A-Z0-9]{10})/) || [])[1] || null;
  const idImagen = src => ((src || '').match(/\/images\/I\/([^._]+)/) || [])[1] || null;
  const unicos = lista => [...new Set(lista.filter(Boolean))];
  // «Comprados juntos habitualmente»: el botón de comprar todo lleva los ASIN del lote, con este libro el primero.
  const juntos = unicos(todos('[id^="sims-productBundle"] [data-asins]')
    .flatMap(e => (e.getAttribute('data-asins') || '').match(/[A-Z0-9]{10}/g) || [])).filter(a => a !== propio);
  // Opiniones: ni nombre ni perfil de quien las escribe.
  const vistas = new Set();
  const opiniones = todos('[data-hook="review"]').map(r => {
    const cuerpo = r.querySelector('[data-hook="reviewRichContentContainer"], [data-hook="review-body"], [data-hook="reviewText"]');
    const cuando = T(r.querySelector('[data-hook="review-date"]')?.innerText).match(/Reseñado en (.+?) el (.+)$/) || [];
    return {
      texto: T(cuerpo?.innerText), titulo: T(r.querySelector('[data-hook="reviewTitle"], [data-hook="review-title"]')?.innerText) || null,
      estrellas: Number((T(r.querySelector('[data-hook="review-star-rating"], [data-hook="cmps-review-star-rating"]')?.innerText).match(/(\d)(?:[.,]\d)?\s*de\s*5/) || [])[1]) || null,
      pais: (cuando[1] || '').replace(/^(el|los|las|la) /i, ''), fecha: cuando[2] || null, verificada: !!r.querySelector('[data-hook="avp-badge"]'),
      util: T(r.querySelector('[data-hook="helpful-vote-statement"]')?.innerText) || null,
    };
  }).filter(o => o.texto.length >= 20 && !vistas.has(o.texto) && vistas.add(o.texto));
  // Textos de la editorial («Contraportada», «Biografía del autor», «Críticas»…), cada uno con su título.
  const editorial = todos('#editorialReviews_feature_div h3, #editorialReviews_feature_div h4')
    .map(h => ({ titulo: T(h.innerText), texto: T(h.nextElementSibling?.innerText) })).filter(e => e.titulo && e.texto);
  // «Más información del producto»: láminas de la editorial y tabla de otros libros del autor.
  const aplus = {
    texto: T(q('#aplus_feature_div')?.innerText).replace(/^Más información del producto\s*/i, '').slice(0, 6000),
    imagenes: unicos(todos('#aplus_feature_div img').map(i => i.getAttribute('data-src') || i.getAttribute('src'))).filter(u => /aplus-media/.test(u)),
    asins: unicos(todos('#aplus_feature_div a').map(a => asinDe(a.getAttribute('href')))).filter(a => a !== propio),
  };
  const videos = todos('[data-video-url]').map(v => ({ titulo: T(v.getAttribute('data-title')), url: v.getAttribute('data-video-url'),
    asin: v.getAttribute('data-product-asin'), de: T(v.getAttribute('data-vendor-name')) || null }))
    .filter((v, i, a) => v.url && a.findIndex(w => w.url === v.url) === i);
  // Otros idiomas de la misma obra: «1,8410256355» es la posición y el ASIN de esa edición.
  const idiomas_obra = todos('option[id^="native_media_language_"]').map(o => ({ idioma: T(o.innerText),
    asin: ((o.getAttribute('value') || '').match(/,([A-Z0-9]{10})$/) || [])[1] || null })).filter(o => o.idioma && o.asin);
  return JSON.stringify({
    url: location.href, titulo_pagina: pagina, titulo: T(q('#productTitle')?.innerText),
    no_encontrada: /no encontrada|Page Not Found|perro/i.test(pagina) && !q('#productTitle'),
    captcha: !!q('form[action*="validateCaptcha"], #captchacharacters'),
    formatos, detalles, mas_vendidos, migas, migas_nodos, pvp, firma, autores_tarjeta, carruseles,
    bio_editorial: T(bioEditorial?.nextElementSibling?.innerText) || null,
    disponibilidad: T(q('#availability')?.innerText) || null,
    // Histograma 5★…1★: una fila por estrella con su porcentaje (aria-label o texto). Carga diferida (ADR 0011): solo
    // está si la ficha ya lo pintó; reading_amazon_market.ficha_histograma lo interpreta.
    histograma: [...document.querySelectorAll('#histogramTable tr, #histogramTable li, #cm_cr_dp_d_rating_histogram li, [data-testid="ratings-histogram-rows"] a')]
      .map(f => T(f.getAttribute('aria-label') || f.querySelector('[aria-label]')?.getAttribute('aria-label') || f.innerText)).filter(Boolean),
    // «Nuevo y de segunda mano desde…» / «Segunda mano desde…» (otros vendedores): lo interpreta ficha_segunda_mano.
    segunda_mano: [...document.querySelectorAll('#olpLinkWidget_feature_div, #usedAccordionRow, #usedBuySection')]
      .map(e => T(e.innerText)).filter(Boolean).join(' | ') || null,
    precio: T(q('#corePriceDisplay_desktop_feature_div .apex-pricetopay-value [aria-hidden="true"]')?.textContent) ||
      T(q('#corePriceDisplay_desktop_feature_div .a-price .a-offscreen')?.textContent) ||
      // La ficha del Kindle no lleva ese bloque: su precio de compra va aquí (27/12, B0HXTPLMXJ).
      (formatos.some(f => f.seleccionado && /kindle/i.test(f.nombre)) && T(q('.apex-core-price-identifier .apex-pricetopay-accessibility-label')?.textContent)) || null,
    // Audible pinta el de socio y el de compra; el de socio es siempre el menor (lo elige reading_amazon_market).
    precios_audible: [...document.querySelectorAll('.adbl_bb_pay_price .a-offscreen')].map(e => T(e.textContent)).filter(Boolean),
    // Id de la imagen principal de esta ficha (papel, Kindle o Audible): la portada propia de su formato.
    portada: ((q('#landingImage, #ebooksImgBlkFront, #imgBlkFront, #main-image')?.getAttribute('src') || '').match(/\/images\/I\/([^._]+)/) || [])[1] || null,
    comprados_juntos: juntos, opiniones, editorial, aplus, videos, idiomas_obra,
    // «Los clientes dicen»: resumen que Amazon hace con IA. Solo sirve de apoyo a nuestros textos; no se publica.
    resumen_opiniones: T(q('[data-testid="overall-summary"]')?.innerText) || null,
    descripcion: T(q('#bookDescription_feature_div')?.innerText).replace(/\s*Leer (?:más|menos)$/i, '') || null,
    valoracion: T(q('#acrPopover')?.getAttribute('title')) || null, valoraciones: T(q('#acrCustomerReviewText')?.innerText) || null,
    descuento: T(q('#corePriceDisplay_desktop_feature_div .savingsPercentage')?.innerText) || null,
    comprados_mes: T(q('#socialProofingAsinFaceout_feature_div')?.innerText) || null,
    numero_uno: T(q('#zeitgeistBadge_feature_div .cat-link')?.innerText).replace(/^en /, '') || null,
    serie_texto: T(q('#seriesBulletWidget_feature_div')?.innerText) || null,
    imagenes: unicos(todos('#altImages li').filter(l => !/video/i.test(l.className)).map(l => idImagen(l.querySelector('img')?.getAttribute('src')))),
    muestra: !!q('#pbooksReadSampleButton, #ebooksReadSampleButton, #litb-read-frame, [id*="ReadSampleButton"]'),
  });
})()
