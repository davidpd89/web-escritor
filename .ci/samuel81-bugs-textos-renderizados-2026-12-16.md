# samuel81 · bugs de texto tal como lo ve el lector (16/12/2026)

Recorrido: `qa/textos_renderizados_lector.py` (Playwright `chromium.launch()` sin opciones, contra producción) sobre
131 páginas: 80 fichas variadas (sagas, novedades, clásicos, sin precio), 20 autores, 15 editoriales, portada,
Cuaderno y géneros; texto de los nodos visibles + `title`/`aria-label` + alt de portadas + sinopsis. Cruzado con
`data/reading-catalogue/libros/*.json` (26.125 fichas publicadas) para medir la clase de cada fallo.
Errores de consola/red: solo 404 en `/lecturas/`, `/autores/`, `/generos/` (rutas que probé a ciegas; no existen, no es bug).

## Arreglado

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| «Pensad en Flebas (OZ EDITORIAL)»: la colección/sello de Amazon pintada en listas, alt, aria-label, og:image:alt y botón compartir | `/recomendaciones/editoriales/oz-editorial/` (1.757 títulos publicados llevan «(SELLO)») | `list_book`, `image()` y otras 12 salidas usaban `b['titulo']` crudo; el resto de la web usa `display_title` (03/12) | `scripts/build-reading-catalogue.py`: todas esas salidas pasan por `display_title` | `tests/test_textos_renderizados_lector.py::TituloSinColeccionEnListasTest` |
| «La editorial la incluye en .» (frase sin materia) | ficha `las-tablas-del-mago-…-9791388228049` (17 fichas) | el filtro de «salud» de `reading_taxonomy.repair_inherited_health` dejaba la lista vacía | `reading_taxonomy.py` quita la frase entera si no queda materia; `reading_normalizar.FRASE_VACIA` la quita al entrar; datos reparados | `FraseVaciaDeMateriaTest` (incluye guardia sobre el catálogo publicado) |
| Títulos con subtítulo vacío o signo suelto: «Vol. 4: .», «tomo I:», «La gotita , la esencia», «prácticas .» | 25 fichas (41 campos); p. ej. isbn-9788448873240 | Amazon deja el subtítulo vacío; solo se limpiaba el literal «null» | `reading_normalizar.signos_sueltos` (en `normalizar_titulo` y en `descripcion_breve`); datos reparados con la misma función | `TituloConSignosSueltosTest` (casos + idempotencia + guardia del catálogo) |
| Fechas ISO a la vista: «Última comprobación 2026-10-03», «Revisión de esta colección: 2026-08-21» | `/editoriales/`, `/editoriales/<sello>/`, `/cuaderno/temas/<tema>/` | los builders pintaban el ISO dentro de `<time>` | `scripts/fecha_es.py` (`fecha_larga`) en `build-editoriales.py` y `build-topic-collections.py`; el `datetime=` sigue ISO | `FechasEnEspanolTest`; `qa/cuaderno-topics-browser.mjs` actualizado a «21 de agosto de 2026» |
| Contadores de filtros sin separador de miles estáticos: «(19980)» (el JS los pone «19.980» solo al filtrar) | `/recomendaciones/` con JS lento o sin JS | `facet_group.badge` sin formato | `badge` usa el mismo separador que `assets/reading-catalogue.js` | `tests/test_reading_facet_counts.py` |

Nota de datos: la reparación toca 30 ficheros de `data/reading-catalogue/libros/` (58 líneas) con el mismo código que
usa la carga (idempotente); la próxima carga no reintroduce nada porque `normalizar` lo aplica al entrar.

## Sin arreglar

| Hallazgo | Motivo |
|---|---|
| Pie «Anterior · Siguiente»: «19768 de 26125» sin separador de miles | cae en `assets/v1-editorial-interior-v4.js`, que toca la PR abierta samuel58/page-order-trozos; anotado para esa PR (`toLocaleString('es-ES')`) |
| `aria-label` de tarjetas del catálogo con título crudo (`build-reading-catalogue.py` ~2514-2518) | línea que edita la PR abierta samuel73 (accesibilidad de tarjetas); misma clase, mismo `display_title` |
| Sinopsis acabadas sin punto («…Men’s Health», «…nuevo capítulo») | las cortadas en origen las lleva la PR abierta samuel57 |
| Comillas rectas sin cerrar en 2 títulos de la fuente (`" Las victimas…`, `"Por mi raza…” :palabra`) y «……» en ~26 títulos antiguos (`......`) | son el título real de la fuente (digitalizaciones); arreglarlos exige decisión editorial, no regla |
| `alt` repetido en páginas de sello (mismo libro en dos secciones) | no es error: el mismo libro aparece dos veces con el mismo alt; cambiarlo es rediseño de accesibilidad |
| `Género: Todos ▾`, `alt=""` de avatar/banner de la portada | falsos positivos del recorrido (etiqueta de un `<select>`; imágenes decorativas junto a texto) |
| 76 sinopsis completas con «frase.Otra» sin espacio, 31 acabadas en «:», 171 `sinopsis_breve` con «.…» | no se pintan en las páginas recorridas con ese aspecto; pendientes de medir en pantalla en otra ronda |

## Verificaciones

- `python -m pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_textos_renderizados_lector.py tests/test_reading_normalizar.py tests/test_reading_sustitucion.py tests/test_listas_amazon.py tests/test_reading_facet_counts.py`: ver resultado en la PR.
- Los tests que leen páginas generadas (`recomendaciones/index.html`, `editoriales/index.html`) no corren en el worktree ligero (sparse): los corre CI.
- Recorrido de regresión: `python qa/textos_renderizados_lector.py [--origen …] [--capturas]` (escribe en `qa-artifacts/`).
- Pendiente: repetir el recorrido tras el despliegue para confirmar en producción los cinco arreglos.
