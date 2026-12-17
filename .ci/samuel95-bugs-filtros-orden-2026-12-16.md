# samuel95 · filtros y ordenación del catálogo (ronda 95) · 2026-12-16

Zona: `/recomendaciones/` (filtros, ordenación, URL, vacío, teclado, móvil). Recorrido contra la web publicada
(26 125 fichas, 24 285 visibles). No se generó el catálogo en local: la salida completa ocupa varios GB y el disco
compartido tenía <1,5 GB libres.

## Fallos

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Teclado: al marcar o desmarcar una casilla de faceta (género, tipo, formato) el foco cae a `<body>` | Tabular a «Historia», Espacio; `document.activeElement` pasa a `BODY` y Tab vuelve a empezar la página | `renderFacets` sube las casillas elegidas con `list.prepend(...ordered)`; mover un nodo del DOM le quita el foco | Recordar el elemento con foco antes de reordenar y devolvérselo después (`assets/reading-catalogue.js`) | `tests/test_catalogo_filtros_foco_rango.py` (contrato + el código anterior debe incumplirlo) y `qa/catalogo-filtros-orden-recorrido.mjs` (Espacio y foco) |
| Precio negativo en la URL (`#precio_min=-5`, `#precio_max=-1`) se aplica como filtro | Abrir `/recomendaciones/#precio_min=-5`: «Desde -5 €», 22 981 libros (faltan los sin precio); `#precio_max=-1`: 0 libros | `fieldValue`/`setField` leían el número sin respetar el `min`/`max` del campo | `outOfRange`: un número fuera de rango no es filtro y se limpia al restaurar desde la URL | mismos tests (`urlsRaras` en el recorrido: sin chip, sin cambio de recuento, campo limpio) |

Clase de fallo: «re-render que mueve/destruye el nodo enfocado» (revisados chips activos, «Eliminar filtros», opciones de
ampliar búsqueda, salto de página y paginador: ya devuelven el foco al encabezado/chip) y «campo con min/max leído sin
validar» (solo existe en precio; las fechas ya se validan al leer).

Verificado antes/después sin tocar producción: el recorrido con el JS publicado da 7 fallos (2 fallos de fondo); con
`assets/reading-catalogue.js` servido por una ruta de Playwright sobre la web publicada da 0.

## Comprobado sin fallos

- Paridad del motor contra el oráculo (`qa/catalogue-filter-parity.mjs` sobre la publicada): 318 consultas, 130 con página > 1, OK.
- 40 combinaciones aleatorias (semilla 95) por la interfaz de escritorio: recuento = tarjetas (24 o menos) y «Página 1 de N»;
  la URL refleja cada filtro; al recargar se restauran recuento, controles y tarjetas; quitar filtros en orden inverso
  recupera cada estado previo y el inicial; las combinaciones vacías muestran mensaje y «Restablecer»/«Eliminar filtros» sale.
- Cada ordenación sola y en las vistas Novedades/Próximos/Todos: fecha y precio ordenan bien en primera y última página, sin
  precio / sin fecha al final.
- Móvil (390×844): hoja «Filtrar» (el botón «Ver N libros» coincide con el recuento y cierra la hoja), hoja «Ordenar»,
  URL, recarga, sin desbordar en horizontal.
- URLs raras: orden/estado/género/extensión inexistentes y `desde=notadate` se ignoran; `pagina` fuera de rango se ajusta.
- Diseño (no es fallo): los cambios de filtro reemplazan la entrada del historial; paginar y las pestañas la empujan.
  «Atrás» desde la página 2 restaura la 1 con sus filtros; «Atrás» desde una página sin paginar sale del catálogo.

## Pendiente / no verificado

- El `?v=` de `reading-catalogue.js` sube 95 → 96 (`scripts/bump-asset-version.py`). Re-mirar `origin/main` justo antes del merge.
- `tests/test_builders_versiones_vigentes.py` y `tests/test_check_asset_versions_raiz.py` no se pudieron ejecutar en el worktree
  ligero (`materializar_generados.py --asegurar` falla sin las páginas generadas); los valida la CI.
- El recorrido `qa/catalogo-filtros-orden-recorrido.mjs` no está en `recommendations-browser-qa.yml` (no se tocan workflows);
  ejecutar con `node qa/catalogo-filtros-orden-recorrido.mjs <publicada|local> [informe.json]`.
- Sin comprobar: ordenación por «ventas», valoración y descuentos (dependen de `reading-market.json`, que la QA vacía).
- PR abiertas de la zona: ninguna toca filtros/ordenación (#2288 y el filtro de género ya están en main).
