# Contrato de la tarjeta y la ficha de libro

Cada página estática del catálogo contiene como máximo 48 libros, con canónica propia y enlaces de continuación. El hub activa búsqueda y filtros globales tras validar todos los lotes de la misma versión. Si falla la carga, conserva las tarjetas locales y los enlaces estáticos sin ofrecer una búsqueda parcial.

Todas las tarjetas del catálogo (`/recomendaciones/`) y todas las fichas (`/recomendaciones/libros/<slug>/`) se generan con la misma plantilla a partir de los datos de Amazon y del catálogo. No hay ajustes a mano por libro: si un libro no encaja, se corrige el dato o la regla, nunca la página.

Los límites están en un único sitio, `scripts/build-reading-catalogue.py`, junto a `tags()`:

| Constante | Valor | Qué fija |
|---|---|---|
| `CARD_TAGS` | 2 | Etiquetas en la tarjeta (las más informativas: género, temporada, temática, época, contenido; sin edad) |
| `DETAIL_TAGS` | 8 | Etiquetas en la ficha, con el mismo orden de prioridad |
| `CARD_TITLE_CHARS` | 44 | Título de tarjeta: cabe en 2 líneas; si no, variante corta o corte por palabra con «…» |
| `CARD_SYNOPSIS` | 200 | Descripción de tarjeta sin distintivo |
| `CARD_SYNOPSIS_BADGE` | 150 | Descripción de tarjeta con distintivo, para que todas las tarjetas midan lo mismo |
| `NOVELTY_DAYS` | 30 | Ventana de «Novedad» |

## Distintivo

- **Próximamente**: la fecha de publicación es posterior a hoy.
- **Novedad**: se publicó entre hoy y 30 días atrás.
- **Nada**: se publicó hace más de 30 días.

«Hoy», en la generación, es la última `fecha_actualizacion` del catálogo (`data_anchor`), no el reloj. Así, dos generaciones con los mismos datos dan las mismas páginas. En el navegador, `assets/reading-catalogue.js` recalcula el distintivo cada día con la misma ventana de 30 días, de modo que una página antigua no muestra «Novedad» de más.

## Contenido fijo de la tarjeta

Cada tarjeta lleva siempre, en este orden (diseño sin caja, maqueta aprobada el 11/12/2026):

1. Portada, con el distintivo («Novedad» o «Próximamente») como cinta pequeña en su esquina inferior derecha.
2. Fecha de publicación.
3. Título en 3 líneas como máximo; el título completo va en `aria-label`.
4. Autoría y editorial enlazadas, y páginas.
5. Géneros como texto (`CARD_TAGS` como máximo), sin cajas ni colores.
6. Descripción.
7. Cuatro filas de formato: tapa dura, tapa blanda, Kindle y audiolibro, con precio, «Ver precio» (solo el formato de la propia edición, aún sin precio barrido) o «Buscar» en esa sección de Amazon. Un formato hermano sin precio no se enlaza: puede estar agotado o ser otra edición.
8. Una fila de enlaces: «Ver ficha» y «Comprar en Amazon» (texto, no botón). «Ver ficha» lleva dentro, oculto a la vista, « de <título>»: como el título abre Amazon, es el único enlace de la tarjeta a nuestra ficha y su texto tiene que decir a qué libro lleva. Tarjetas y listas lo pintan con la misma función, `ficha_link`.

Toda la tarjeta abre Amazon: el enlace del título se estira sobre ella (`::after`) y los demás enlaces (autor, editorial, género, formatos, «Ver ficha») quedan por encima y siguen a su destino.

## Portada provisional

Un libro sin cubierta editorial (`generated_cover`) lleva la portada que dibuja `scripts/portada_provisional.py`, el único componente: papel crema, doble filete dorado, título en Instrument Serif y autor y editorial en versalitas. Hay una sola variante (A), elegida a partir del ISBN (`variante()`). La web la pinta con marcado y CSS (`pcover*` en `assets/reading-catalogue.css`, en tarjetas, fichas y listas); `render()` dibuja la misma como imagen WebP para la ingesta, Telegram y Open Graph. No hay colores al azar.

Comprar y la casilla del formato principal usan el mismo enlace de Amazon (`amazon_destination`).

## Comprobación y cuarentena

`tests/test_reading_card_contract.py` comprueba tres cosas:

- las reglas, sobre casos límite;
- todas las tarjetas publicadas: título, dos etiquetas como máximo, cuatro filas de formato y «Ver ficha»;
- todas las fichas publicadas: enlace de compra, portada, autores, ISBN en los datos estructurados y editorial.

`scripts/check-internal-graph.py` recorre todas las páginas y falla (`generic-anchor`) si una enlaza una página nuestra solo con textos como «Ver ficha» o «Leer más». Vale con que otro enlace de esa página al mismo destino sea descriptivo. No cuenta el `aria-label`.

Los clics en «Ver ficha» se miden como `ver-ficha-tarjeta` y `ver-ficha-lista` desde el 29/12/2026.

Las fichas usan las mismas reglas, con `DETAIL_TAGS` en lugar de `CARD_TAGS`.

Antes de construir, la carga diaria aparta los libros con datos malos (`scripts/reading_quarantine.py`). Así un libro malo no frena el lote:

- un libro nuevo que no valida sale del lote;
- un libro ya publicado que llega con una actualización mala sigue en línea con su versión de `HEAD`;
- lo apartado queda en `data/reading-quarantine.json` con su motivo y su fecha, se reintenta en la carga siguiente y aparece en el cuerpo del PR.

La carga sigue parando cuando el problema es de reglas y no de datos: un error que no nombra un libro, un libro publicado que falla sin haber cambiado o más de `MAX_BOOKS` libros apartados.

Las páginas de autor y de editorial también llaman a `tags()`, pero sin tope: ahí se listan todos los temas del autor o de la editorial.
