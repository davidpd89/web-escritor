# Conciliar pendientes: catalogo-movil-david, david-15-12, principio-david, gsc-indexacion, formatos-kindle-audible (24/12/2026)

Base: origin/main 5bc1b02b77d. Pruebas: `gh pr view`, `git grep` en origin/main, producción https://davidportodiaz.com con
Playwright (390x844, móvil, headless, cerrado al acabar) y el catálogo de datos de main.

## Tabla

| Fila | Resultado | Prueba |
|---|---|---|
| catalogo-movil-david/001 (cabecera «Hechas por Claude…») | abierta (nota) | quedan hijas abiertas |
| catalogo-movil-david/002 cabecera + iconos Telegram/Discord | **David** | 390x844: los iconos siguen debajo del h1, junto a «Resumen de la semana» |
| catalogo-movil-david/003 placeholder del buscador | cerrada | producción: placeholder «Buscar por título, autor o ISBN», sin línea encima, borde azul |
| catalogo-movil-david/004 chips de género | **David** | siguen en scroll lateral; espera elección de referencias |
| catalogo-movil-david/005 filtros/ordenar | abierta → **David** (1 punto) | 390x844: no recarga (hash), abre Subgénero tras Género, botones azules, «Filtrar · 1 activo» en una línea (48 px), baja a resultados, valores sin libros ocultos (`reading-catalogue.js:527`). Queda el enlace a /cuaderno/ del estado vacío |
| catalogo-movil-david/006 botón compartir | cerrada | producción: 48 botones de compartir en /recomendaciones/; `navigator.share` en `assets/reading-catalogue.js` |
| catalogo-movil-david/007 «-X %» en rojo | cerrada | producción: `.catalogue-format__off` color rgb(179,38,30) |
| catalogo-movil-david/008 formatos con «Buscar» | cerrada | producción: 0 enlaces «Buscar» en tarjetas; Kindle/Audible sin libro → prueba gratis (#2291) |
| david-15-12/002-006 caja de precio, Kindle/Audible, páginas, cinta | cerrada | #2291 fusionada 15/12; ficha «Sangre roja…»: «Tapa blanda 16,00 €» sin «—» + pruebas Kindle Unlimited/Audible |
| david-15-12/008-010 chips, desplegable género, modal Ordenar | cerrada | #2302 fusionada 15/12 |
| david-15-12/012 testeo en vivo | cerrada | `.ci/gpt-prueba-vivo-2026-12-15.md` en main |
| david-15-12/013 hallazgos GPT | cerrada | #2297, #2298, #2303 fusionadas; verificada 23/12; editoriales sin enlace siguen en revisar-17-12 |
| david-15-12/014 samuel44 | cerrada | #2296 y #2291 fusionadas |
| david-15-12/015 fuente 2 por autor | cerrada | #2304 fusionada 15/12 |
| david-15-12/016 páginas de editoriales | cerrada | #2299 y #2305 fusionadas (579 + 16 fichas, Wikidata) |
| david-15-12/001, 007, 011 (cabeceras) | cerrada | sin hijas abiertas; sección david-15-12 eliminada |
| principio-david/001 reparar en origen | cerrada | `scripts/reparar_en_origen.py` + `tests/test_reparar_en_origen.py` en main |
| principio-david/002 QA de código rojo no pierde carga | abierta → **David/jefe** | #2259 fusionada; el QA de navegador no es obligatorio (ruleset: public-artifact-contract y Marcadores de salto de CI) |
| gsc-indexacion (4 filas) | abiertas | dependen de Google; una con fecha futura (2027-01-13); línea de estado 24/12 |
| formatos-kindle-audible/001 «Sangre roja y poder azul» | abierta | sistema y contrato en main, pero la ficha en producción sigue sin Kindle: `formatos_amazon_buscados` 2026-12-13, hoy `discovery_reason` = hito (entra en la próxima carga); 17.742 publicados aún en relleno `metodo` |

Cerradas: 22 ficheros borrados (17 de david-15-12 contando `_seccion.md`, 4 de catalogo-movil-david y 1 de principio-david).
Índice regenerado: `python scripts/pendientes_indice.py` y `--comprobar` → 184 entradas en 13 secciones, válidas.

## Lista de David (qué hay que decidir)

1. Cabecera del catálogo: ¿iconos de Telegram/Discord junto al título «Catálogo» o fuera de la cabecera (en la guía)?
2. Chips de género: elegir uno de los formatos de `.ci/referencias-menu-categorias.md` para sustituir el scroll lateral.
3. Estado vacío de filtros: ¿quitar el enlace «Explorar las guías de lectura» (/cuaderno/)? Aporta poco a SEO (solo sale si no hay resultados).
4. QA de navegador: ¿debe ser obligatorio para cambios de motor? Ahora la normativa (23/12) lo prueba después de desplegar.

## Fallos

Ningún fallo pequeño y no visual que se pueda arreglar aquí: lo de «Sangre roja» lo resuelve la carga (cola `hito`) y no
hay PR aparte.

## Pendiente

- Recomprobar la ficha de «Sangre roja y poder azul» tras la próxima carga que consulte Amazon.
- GSC en enero (desde 2027-01-13 los sellos de 3-5 libros).

## Nota de CI

Al empujar, el último run completado de «Contratos en main tras fusionar» en main era failure (12c37fa2c8, 24/12 01:35). Esta PR solo toca `.ci/` (puerta previa local en verde: test_pendientes_por_fichero y test_validate_fija_route_ages); el auto-merge espera a los checks obligatorios.
