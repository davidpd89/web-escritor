# Enlaces de afiliado de Amazon.es para la web de recomendaciones (14/12/2026)

Tarea solo de investigación y documentación; no se ha tocado código. Etiqueta de la web: `davidporto-21` (`data/reading-intake-config.json` → `amazon_partner_tag`; `AUTHOR_TAG` en `scripts/build-reading-catalogue.py`).

## Fuentes y nivel de confianza
- **Oficial, leído literalmente** (afiliados.amazon.es): `/help/node/topic/GRXPHT8U84RAYDXZ` (tarifas estándar), `/help/operating/promotions` (bonificaciones), `/help/operating/policies` (solo ~40.000 de 106.000 caracteres literales; el resto, resumen).
- **ChatGPT Instant (9263)**: <https://chatgpt.com/c/6b1f9749-2d74-83eb-9961-a6c909232b33>. **Contradicho por las páginas oficiales** en: comisión de libros (dijo 7 %; oficial 5 %), URL de Kindle Unlimited (dijo `/kindle-dbs/hz/signup`; oficial `/kindleunlimited?tag=`), Prime (dijo `/pruebaprime`). Solo se usa aquí lo que coincide con Amazon o está marcado como "no confirmado".
- Edge 9270 (SiteStripe): **no estaba abierto** (sin respuesta), así que no se ha visto la URL que genera SiteStripe. Pendiente.

## Tabla de enlaces
| Tipo | URL plantilla | Comisión / bonificación (oficial) | Hoy en la web | Dónde encaja |
|---|---|---|---|---|
| Producto por ASIN (libro, ebook) | `https://www.amazon.es/dp/{asin}?tag={tag}` | 5 % libros; 5 % libros Kindle | Sí (formatos, `reading_amazon_market.py`) | Ficha, catálogo |
| Búsqueda por formato | `https://www.amazon.es/s?k={q}&i={stripbooks\|digital-text\|audible}&tag={tag}` | Comisión por compra posterior (5 % libros) | Sí (`amazon_format_search`) | Ficha (formato sin ASIN comprobado) |
| Búsqueda por ISBN / autor | `https://www.amazon.es/s?i=stripbooks&k={q}&tag={tag}` ; `...&rh=p_27:{autor}&tag={tag}` | Ídem | Sí | Ficha, página de autor |
| Página de autor | `https://www.amazon.es/stores/author/{id}?tag={tag}` | Compras posteriores, 5 % | Sí (autor, apoyo, comunidad) | Página de autor |
| Kindle Unlimited, prueba | `https://www.amazon.es/kindleunlimited?tag={tag}` | **3,00 €** por prueba gratuita (KU como producto: 0 % estándar) | Sí (`KINDLE_UNLIMITED_TRIAL`) | Ficha con ebook, página propia |
| Audible, prueba gratis | Oficial: `https://www.amazon.es/hz/audible/mlp/mdp/discovery?actionCode=AMSTM1450129210001&tag={tag}` | **10 €** prueba gratis; **15 €** suscripción | Sí, pero con otra ruta: `/hz/audible/mlp/membership/plus?actionCode=AMSTM1450129210001&tag={tag}` | Ficha con audiolibro, página propia |
| Audible desde un audiolibro | ChatGPT: `/hz/audible/mlp/mfpdp/{asin}?actionCode=AMSTM1450129210001&tag={tag}` | Mismo bonus (no confirmado) | No | Ficha; **no confirmado en Amazon**, comprobar con SiteStripe |
| Prime, prueba | Oficial: `https://www.amazon.es/amazonprime?_encoding=UTF8&primeCampaignId=prime_assoc_ft` (etiqueta visible: `/pruebaprime`); añadir `&tag={tag}` | **3,00 €** | No | Página propia (envíos, lectura) |
| Amazon Music Unlimited, prueba | `https://www.amazon.es/gp/dmusic/promotions/AmazonMusicUnlimited?tag={tag}` (ChatGPT; no confirmado) | 3,00 € | No | No prioritario |
| Enlace corto SiteStripe | `https://amzn.to/{código}` (lo genera Amazon) | Según destino | No | Solo redes; en la web, URL completa |

Otros bonus oficiales (España): Prime Video 3 €, Prime Student 3 €, Prime "prueba primero, paga después" 2 €, Lista de Bodas 3,50 €, Lista de Nacimiento 1,50 €. Sin interés para libros.

## Comisiones estándar (oficial, Amazon ES)
Libros y Audiolibros Audible: 5,0 %. Libros Kindle: 5,0 %. Kindle Unlimited: 0 % (solo cuenta la bonificación). Ebooks Kindle gratuitos: sin comisión si se cumplen 10.000 descargas y 80 % de gratuitos en el mes.

## Cookie y atribución (oficial, políticas)
- Sesión de 24 h desde el clic.
- Producto añadido a la cesta en esa sesión: pedido válido hasta 89 días desde el clic (no 90).
- Bonificaciones: el alta debe hacerse desde el enlace especial (no hace falta terminar la prueba, según ChatGPT; no verificado).

## Restricciones
- **Aviso de afiliado**: obligatorio, claro y conciso, en el momento (sin texto fijo). La web ya lo lleva (`TRIAL_NOTICE`). Falta un aviso general "Como afiliado de Amazon obtengo ingresos por las compras adscritas" si no consta en el pie (no comprobado aquí).
- **Acortadores**: no se permite uno que impida ver que el destino es Amazon (cláusula 6(w), resumen). Usar URL completa o `amzn.to`.
- **Email/newsletter**: según resumen, permitido solo si el destinatario lo ha solicitado; no se ha leído el texto literal. Prudencia: enlazar a la ficha de la web.
- `rel="sponsored nofollow noopener noreferrer"` ya usado en la web.
- **PA-API**: ChatGPT dice que se retiró el 15/05/2026 y la sustituye Creators API (no verificado por mí). Para enlaces manuales no hace falta API.
- No copiar precios de Amazon a mano: la web ya los toma con fecha de comprobación.

## Diferencias a resolver
1. **Audible**: la web usa `/mlp/membership/plus?actionCode=...`; la tabla oficial indica `/mlp/mdp/discovery?actionCode=...`. Ambos llevan el mismo `actionCode`, pero solo el segundo es el que Amazon documenta. Recomendación: comprobar en SiteStripe (9270, cuando haya sesión) la URL generada y alinear.
2. KU: la plantilla oficial es `http://www.amazon.es/kindleunlimited?tag=...`; la web ya la usa (con https).

## Recomendación priorizada
1. **Mantener** ASIN/búsqueda en fichas (ya hecho; 5 %).
2. **Alinear la URL de Audible** con la oficial `mdp/discovery` (bajo esfuerzo, mayor bonus: 10 €/15 €).
3. **Página propia "Prueba Audible y Kindle Unlimited"** (guía de audiolibros y de lectura digital) con ambos enlaces y aviso: aporta bonus fijos sin recargar las fichas.
4. **Prime**: módulo contextual en una página de guía, con `primeCampaignId=prime_assoc_ft&tag={tag}` (probar atribución).
5. **Audible por audiolibro** (`mfpdp/{asin}`): solo tras confirmar la URL en SiteStripe y tener ASIN de audio verificado.
6. Etiquetas de seguimiento diferenciadas por superficie (ficha, autor, guía) creadas en la cuenta de Afiliados: mide qué paga.
7. No poner cinco botones por tarjeta de catálogo; formatos alternativos solo en la ficha.

## Pendiente
- Ver SiteStripe (Edge 9270 no estaba abierto) y confirmar URL de Audible y KU generadas.
- Leer la parte literal de políticas sobre email, acortadores y aviso.
- Confirmar el aviso general de afiliado en el pie.
- Implementación de código: la hace otro trabajador.
