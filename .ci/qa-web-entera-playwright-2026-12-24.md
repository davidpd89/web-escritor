# QA de la web entera con Playwright (24/12/2026)

Fila: `.ci/pendientes/formatos-precios/2026-12-22-copilot-qa-web-entera.md`. Copilot CLI no tiene cuota: el recorrido
lo ha hecho Claude con Playwright (Chromium sin interfaz), en escritorio (1366×900) y en móvil emulado (iPhone 13).

Nota: el encargo decía `https://davidporto.es/`, pero ese dominio no existe (NXDOMAIN, también con 8.8.8.8). El dominio
real es el del `CNAME`: **https://davidportodiaz.com/**.

## Qué se recorrió

- Portada, `/recomendaciones/`, dos fichas de libro, una de autor (`louisa-may-alcott`), una de sello
  (`editorial-espasa`), hubs de autores y editoriales, `/recomendaciones/generos/` (+ `infantil`),
  `/recomendaciones/categorias/` (+ `novela`), novedades de la semana y `/recomendaciones/pagina/2/`.
- En cada una: errores de consola y `pageerror`, respuestas 4xx/5xx, peticiones fallidas, imágenes rotas,
  desbordamiento horizontal (móvil incluido) y enlaces `href="#"`. 539 enlaces internos comprobados con HEAD.
- Catálogo: pestañas (publicados/todos), búsqueda (texto, ISBN, sin resultados, limpiar), faceta, paginación
  («Siguiente», `#pagina=2/543/544/9999/0/abc`, con filtro y página fuera de rango) y botón Atrás. Pestañas del hub
  de autores.
- Sonda de botones: se pulsan todos los botones o `summary` visibles (hasta 40 por página) y se marca cualquiera que no
  cambie nada en el DOM ni la URL.

Resultado general: 0 errores de consola, 0 respuestas 4xx/5xx en páginas reales, 0 imágenes rotas, 0 desbordamientos,
0 enlaces internos rotos.

## Hallazgos

| # | URL / pasos | Esperado | Obtenido | Reproducido | Estado |
|---|---|---|---|---|---|
| 1 | Escribir `/recomendaciones/novedades/` (o `/recomendaciones/catalogo/`) | Lleva a novedades de la semana (como `/novedades/`) | 404 | Sí, escritorio y móvil | **Arreglado** (por método: los atajos de `404-redirect.js` valen también bajo `/recomendaciones/`, sin bucle si el destino es la propia ruta; test en `tests/test-404-redirect-mayusculas.mjs`) |
| 2 | `/recomendaciones/sagas/` | Un índice de sagas | 404 | Sí | Falso positivo: no existe hub de sagas ni ningún enlace a él; las páginas son `/recomendaciones/sagas/<slug>/`. Además **no hay ninguna saga publicada** en los sitemaps (ninguna llega a 3 entregas con `saga_amazon`), así que las sagas no se han podido recorrer. Para David si quiere un hub |
| 3 | Pie en escritorio: «Leer y recursos», «Información», «Legal» no hacen nada al pulsar | — | Sin efecto | Sí | Falso positivo: intencionado (`v1-shell.js`, desde 768 px las columnas van siempre abiertas) |
| 4 | Enlace `href="#"` «Ya publicados» en hubs de autores/editoriales | — | — | Sí | Falso positivo: es una pestaña JS; al pulsar cambian `aria-current`, el hash y la lista |
| 5 | Página 404: petición HEAD a `/recomendaciones/generos/<slug>/` que sale en consola como 404 | — | Error de consola en el 404 | Sí | Falso positivo: es la sonda intencionada de `404-redirect.js` (FUN-05) |
| 6 | Catálogo: «Siguiente →» | Página 2 | Durante ~1 s se ven 48 tarjetas vacías y luego la página 2 correcta | Sí | No tocado: es el primer toque de `reading-catalogue.js` (lo lleva p106) |
| 7 | Catálogo sin JS / antes de cargar: el paginador estático dice «Página 1 de 543» (26.039, todos) y el JS pasa a 504 (24.163, publicados). `/recomendaciones/pagina/2/` cuenta 26.039 | Mismo número de páginas | 543 frente a 504 | Sí | Para David: es la paginación estática para rastreo (todo el catálogo); el enlace «543» con JS acaba en la 504 (se recorta bien). Decidir si las páginas estáticas deben ser solo publicados |
| 8 | Popup de canales (Telegram/Discord) aparece al 70 % de scroll y tapa el paginador | — | Tapa los clics hasta cerrarlo | Sí | Para David (diseño, intencionado) |

Fallos de mis propios scripts (selector equivocado, `select` dentro de un `details` cerrado, esperas cortas) no se
cuentan como hallazgos.

## Verificaciones

- `node tests/test-404-redirect-mayusculas.mjs` → PASS (los casos nuevos fallaban antes del arreglo).
- Tests rápidos de la norma (4 ficheros) → 54 passed.
- `python scripts/puerta_previa.py` → ver PR.

## Pendiente

- Comprobar en producción tras el despliegue que `/recomendaciones/novedades/` redirige.
- Para David: hub de sagas (n.º 2), paginación estática 543/504 (n.º 7), popup sobre el paginador (n.º 8).
