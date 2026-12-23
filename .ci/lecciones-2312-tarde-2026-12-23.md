# Lecciones del 23/12 (tarde) y comprobación de #2713

Fecha: 23/12/2026. Rama `jefe/lecciones-2312`.

## Cambios
- `config/lecciones/publicado-no-es-tener-ficha.json` (#2703): pasa de `revision-manual` a `automatica`; #2703 ya está fusionada. Controles: `scripts/portada_provisional.py`, `tests/test_portada_provisional.py`, `qa/lib/reading-catalogue.mjs` (enLaWeb) y `tests/test_portada_provisional_paridad_js.py`.
- Nueva `config/lecciones/paridad-calendario-con-el-dia-del-builder.json` (#2710, el anchor del calendario): el test de paridad usa `builder.data_anchor`, sin recalcular el día.
- #2722 (`titulo-con-letra-perdida-como-interrogacion`) y #2716 (`fuentes-propias-sin-depender-del-disco`) ya estaban como `automatica`: no se duplican.

## #2713 (etiqueta de edición en el título)
- En origin/main (5b6f4ac), de 26039 libros en la web quedan **4** con «| Edición española» o «(traducción en lengua española)»: isbn-9788466353502, -9788466391238, -9788466391245 y isbn-9791387885298.
- Motivo: ninguna carga desde #2713 (03:17 del 23/12). El último cambio de datos es #2689, que no pasa por el reparador.
- El normalizador de la entrada ya los cubre: `reparar_en_origen.REGLAS['etiqueta_edicion']` aplicado a los datos reales deja **0** (4 reparados). No cambio código ni datos a mano.
- Fuera de #2713 y sin tocar: «El Diablo Cojuelo: Nueva Version Castellana…» (título histórico) y 56 títulos con «(Campaña | Edición con cantos tintados)» o «(Best Seller | Ediciones Conmemorativas)», que son nombres de colección pegados al título. Revisarlo en otra tarea.

## Verificado
- `python tests/test_lecciones.py`: 91 lecciones OK. `tests/test_lecciones_loader.py`: 7 OK.
- `tests/test_reading_title_edition_label.py`: 5 OK.

## Pendiente
- Comprobar que la próxima carga deja 0 títulos con esas etiquetas.
- `render-en-proceso-sin-dia-fijado` (#2710) sigue como `revision-manual`: le falta un test propio.
