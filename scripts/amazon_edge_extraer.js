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
  // Ficha de Audible: tabla «Detalles de Audible» (Duración de la escucha, Narrado por…). Selector sin confirmar en la
  // página real (t25): pendiente de comprobar con un audiolibro de verdad.
  document.querySelectorAll('#audibleProductDetails tr, #audibleProductDetails_feature_div tr').forEach(tr => {
    const l = T(tr.querySelector('th')?.innerText).replace(/:$/, ''), v = T(tr.querySelector('td')?.innerText);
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
  const pvp = (T(q('#corePriceDisplay_desktop_feature_div, #corePrice_feature_div, #apex_desktop')?.innerText)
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
  return JSON.stringify({
    url: location.href, titulo_pagina: pagina, titulo: T(q('#productTitle')?.innerText),
    no_encontrada: /no encontrada|Page Not Found|perro/i.test(pagina) && !q('#productTitle'),
    captcha: !!q('form[action*="validateCaptcha"], #captchacharacters'),
    formatos, detalles, mas_vendidos, migas, migas_nodos, pvp, firma, autores_tarjeta, carruseles,
    bio_editorial: T(bioEditorial?.nextElementSibling?.innerText) || null,
    disponibilidad: T(q('#availability')?.innerText) || null,
    // Histograma 5★…1★: una fila por estrella con su porcentaje (aria-label o texto). Carga diferida (ADR 0011): solo
    // está si la ficha ya lo pintó; reading_amazon_market.ficha_histograma lo interpreta.
    histograma: [...document.querySelectorAll('#histogramTable tr, #histogramTable li, #cm_cr_dp_d_rating_histogram li')]
      .map(f => T(f.querySelector('[aria-label]')?.getAttribute('aria-label') || f.innerText)).filter(Boolean),
    // «Nuevo y de segunda mano desde…» / «Segunda mano desde…» (otros vendedores): lo interpreta ficha_segunda_mano.
    segunda_mano: [...document.querySelectorAll('#olpLinkWidget_feature_div, #usedAccordionRow, #usedBuySection')]
      .map(e => T(e.innerText)).filter(Boolean).join(' | ') || null,
    precio: T(q('#corePriceDisplay_desktop_feature_div .apex-pricetopay-value [aria-hidden="true"]')?.textContent) ||
      T(q('#corePriceDisplay_desktop_feature_div .a-price .a-offscreen')?.textContent) || null,
    // Audible pinta el de socio y el de compra; el de socio es siempre el menor (lo elige reading_amazon_market).
    precios_audible: [...document.querySelectorAll('.adbl_bb_pay_price .a-offscreen')].map(e => T(e.textContent)).filter(Boolean),
    // Id de la imagen principal de esta ficha (papel, Kindle o Audible): la portada propia de su formato.
    portada: ((q('#landingImage, #ebooksImgBlkFront, #imgBlkFront, #main-image')?.getAttribute('src') || '').match(/\/images\/I\/([^._]+)/) || [])[1] || null,
  });
})()
