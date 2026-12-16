# samuel82 · Ronda exploratoria MÓVIL Y TÁCTIL (16/12/2026)

Rama `samuel82/bugs-movil-tactil`. Sin secretos.

## Recorrido (producción, https://davidportodiaz.com, construida desde main)
`qa/recorrido-movil-tactil.mjs`: 360x740 y 414x896, `hasTouch` + `isMobile`, `chromium.launch()` sin opciones.
**191 páginas distintas** (382 pasadas): portada, 5 de catálogo, **60 fichas** repartidas por todo el sitemap, 30 autores,
30 editoriales, 30 géneros, 7 artículos, 28 herramientas/guías/recursos/libros.

| Medida | Resultado |
|---|---|
| Scroll horizontal (`scrollWidth > clientWidth`) | **0** de 382 (máx. 0 px) |
| Elementos que sobresalen del ancho / `pre`, tablas, iframes | 0 / 0 |
| Zoom bloqueado (`user-scalable=no`, `maximum-scale=1`) | 0 |
| Imágenes estiradas o rotas | 0 |
| Errores de consola, `pageerror`, 4xx/5xx | 0 |
| Objetivos que fallan WCAG 2.5.8 (criterio del repo, `qa/target-size-audit.mjs`) | **0** de 382 |
| Botón de compra o pie tapados por un fijo | 0 (salvo la intro animada de la portada, que es la pantalla ENTRAR) |
| Fichas sin enlace de compra / sin portada | 0 / 0 |

Cruce con `data/reading-catalogue.json`: **no hecho** (en el worktree ligero no existe el JSON y el de la carpeta principal es del 9/11).
La variedad de fichas (novedad, clásico, saga, sin precio) se tomó por reparto uniforme del sitemap, no por tipo.

## Fallos
| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Con el menú Explorar abierto, la página de detrás se desplaza (0→300 px con un gesto sobre el fondo oscuro; 0→3.500-3.800 px al seguir arrastrando al llegar al final del menú). Igual con la hoja de Filtros del catálogo (0→300 / 0→5.500) | 360x740 o 414x896 táctil, abrir ☰ (o Filtrar en `/recomendaciones/`) y hacer scroll fuera del panel o pasado su final | Ningún `<dialog>` modal bloqueaba el scroll del fondo; `v1-shell.js` solo restauraba la posición al cerrar (síntoma). Clase: cualquier `showModal()` | `assets/v1-base.css`: `html.v1:has(dialog:modal){overflow:hidden;scrollbar-gutter:stable}` + `dialog:modal{overscroll-behavior:contain}` (cubre menú, hojas de filtros/orden y popups). `?v=` 2→3 | `qa/modal-bloquea-scroll-movil.mjs` (antes: falla 4 casos; después: OK) y `tests/test_movil_tactil_css.py` |
| Botón «×» de la ficha del objeto heredado de 25 px de ancho (declaraba 44) | 360 px, `/recursos/ficha-historia-objeto-heredado/` | `html.v1 :is(…, .record-row) > *{min-width:0}` empata en especificidad con `html.v1 .record-remove` y gana por orden | `assets/objeto-heredado.css`: `html.v1 .record-row>.record-remove{min-width:2.75rem…}`. `?v=` 2→3 | `qa/objeto-heredado-boton-quitar-movil.mjs` (antes 25,0x44,0; después 44x44) y `tests/test_movil_tactil_css.py` |

## Sin arreglar (y por qué)
- Enlaces de 17-22 px de alto (migas `book-breadcrumb` 17 px en ~180 páginas, etiquetas de género 22 px, `summary` de FAQ 21-23 px,
  `.catalogue-upcoming-link` 19 px en índices de autores/editoriales, migas de `/comunidad/` 19 px): **no son fallo bajo el criterio del repo**
  (excepciones de espacio/en línea de WCAG 2.5.8; `target-size-audit` da 0 fallos). Cambiarlos sería rediseño de espaciado.
- Portada: el primer enlace de compra queda bajo la intro animada (`.intro`, `position:fixed`) hasta pulsar ENTRAR: diseño aprobado.
- Falsos positivos del script (documentados en él): superposición de bounding boxes de enlaces en línea que envuelven a dos líneas; botones
  flotantes (guía, asistente, barra Ordenar/Filtrar) que por naturaleza cruzan contenido.
- Zona de otras PR abiertas, no duplicada: etiquetas/nombres accesibles de tarjetas (#2329), CLS del índice de editoriales (#2335).

## Verificación
- `pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_movil_tactil_css.py`: 39 passed.
- Los dos `.mjs` nuevos: falla antes / pasa después contra un servidor estático del worktree (`/prensa.html`, `/recursos/ficha-historia-objeto-heredado/`).
- `qa/interacciones-movil-tactil.mjs` (menú y filtros con toque, en producción): menú y filtros se abren/cierran, caben, sin scroll horizontal;
  el único rojo real era el scroll de fondo (arriba). El resto de avisos del script fueron animación a medio hacer o enlaces en dos líneas.
- **No comprobado**: `scripts/check-asset-versions.py` falla en el worktree ligero (3 páginas fuera del sparse checkout); lo valida la CI.
  El bloqueo con la hoja de Filtros se midió en producción antes del arreglo, no en local después (las fichas/catálogo no están en el worktree).

## Pendiente / continuar
Medir en producción tras el despliegue: `QA_ORIGIN=https://davidportodiaz.com QA_RUTAS=/prensa.html node qa/modal-bloquea-scroll-movil.mjs`.
Prompt para seguir: «Repo web-escritor, rama samuel82/bugs-movil-tactil: comprobar tras el despliegue qa/modal-bloquea-scroll-movil.mjs en producción y la hoja de Filtros de /recomendaciones/ a 360 px.»
