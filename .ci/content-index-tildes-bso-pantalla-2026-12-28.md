# Check content indexes en rojo: «version» de las bandas sonoras y textos de pantalla sin tildes (28/12/2026)

Retoma tras dos atascos (pids 18560 y 24032). El trabajador anterior fusionó #3375 (Atlas en la caché de generados) y se
quedó esperando el run de su rama 52346391635. Pero main siguió en rojo por otra causa:
run 52343182256 (f20cb5110), `COPY TILDES: FAILED (199)` en el job `paginas`.

## Causa (dos clases, las dos llegaron con #3357 y el dato de pantalla del 27/12)

1. **168 «version»** en `… (English Version), en Amazon; otra pestaña`: es el título del disco en Amazon Music
   (`obras.*.musica[].titulo` de `data/reading-pantalla.json`), que se publica tal cual en la fila «Banda sonora» de las
   tarjetas (`extras_amazon._celda`). `obras_pantalla.leer` ya no le pone tildes a propósito; el comprobador no lo eximía.
2. **31 avisos en 13 páginas `/recomendaciones/en-pantalla/`**: #3357 publicó 463 textos propios de películas
   (`data/reading-screen-texts/`) y la construcción los pintaba sin el filtro que sí pasan los textos de autor y sello
   (`unaccented_prose` + `repair_text_record`). Dos están escritos enteros sin tildes (q650314, q1218985).

## Arreglo en origen

- `scripts/check-copy-tildes.py`: `screen_names()` incluye los títulos de los discos y sus paréntesis («(Epic Version)»);
  el emparejamiento usa `(?<!\w)…(?!\w)` porque un título acaba en «)». Nueva `names_in`/`named`: si una página nombra a
  alguien sin duda («Frances y Bobbi», «la estudiante Frances»), sus otras apariciones en mayúscula son ese nombre
  («la voz interior de Frances»); «traducida del Ingles» sigue siendo una falta.
- `scripts/build-reading-catalogue.py`: `publishable_screen_text` en `paginas_pantalla`: descarta (aviso) el texto entero
  sin tildes y repara el resto (intro, diferencias, leer_o_ver, musica, piezas, faq y títulos de fuentes), sin tocar los
  nombres que reconoce `names_in`.
- Tests: `tests/test_identidad_persona.py` (+6).

## Verificado en local

- Los 199 textos del run rojo: 0 siguen señalados. Simulación de los 463 textos de pantalla: 461 publicables, 0 avisos.
- `pytest` de tildes (identidad_persona, copy_tildes_context, reading_copy_tildes_smoke, reading_titulos_tildes,
  reading_textos_tildes_smoke): 65 passed. Batería «antes de cada push»: 62 passed.
- `puerta_previa.py` (16 contratos): pasó de 10 min sin terminar en local; la cubre Actions.

## Fallos y pendientes

- **«Contratos en main» en rojo y ajeno a esto**: `tests/test_css_has_raiz.py::test_trinquete_has_raiz` (10 selectores
  `:has()` con sujeto html/body, tope 9) también falla en origin/main 73967d92b; además run 52341166583 tenía
  `test-atlas-pages.py` (fuente no https en madrid) y `test_registro_idempotente.py`. Puede bloquear los checks
  obligatorios de esta PR hasta que se arregle (tarea aparte).
- Volver a pedir los textos de pantalla q650314 (La fiesta del Chivo) y q1218985 (Los últimos días de Pompeya): ahora no
  se publican. `reading-screen-texts.py pending` no los ve como pendientes porque el JSON existe.
- q30742322 (El acontecimiento) dice «en el JSON de referencia aparece…»: nombre interno que `clean_generated` no caza.
- PR y run en verde de la rama: ver la salida de la sesión (enlaces abajo cuando los haya).
