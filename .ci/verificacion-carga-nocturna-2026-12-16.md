# Verificación de la carga nocturna 15→16/12 (16/12/2026)

## Comprobado
- Runs de reading-catalogue-sync 15→16/12: 49673334539 (schedule 23:23Z), lotes 49682510260, 49690095241 y 49696232097: los 4 `success` (clock, contratos, intake). Catálogo OK: 26.128 libros publicados.
- HTTP 422: ninguno al despachar broken-links ni el siguiente lote. El único 422 del run 49673334539 fue `gh api PUT … merge conflict between base and head` al actualizar la rama de #2330; la carga lo resolvió reconstruyendo sobre main (#2345).
- Fotos de autor (#2286): sin fallo; aviso «5 sin fichero ni alta en el almacén; sus fichas salen sin foto» (miguel-hernandez, ludwig-wittgenstein, william-blake, khalil-gibran, ai-yazawa).
- #2285: CLOSED 16/12 00:12Z (sustituida por #2330, cerrada; luego #2345, abierta, DIRTY/conflicto con main). No se tocó ninguna PR de datos.
- Cuarentena en main: las 3 siguen (el fichero de main es el del 15/12). En la PR #2345 (rama de la carga) solo queda isbn-9781329655430.
  - isbn-9788470749919 e isbn-9788413197845: con el `book_title` de main (lead_clash de #2269) ya no chocan con otra ficha (reproducido sobre el catálogo de main). Se liberan al fusionar #2345.
  - isbn-9781329655430 (título «A», autor «a»): causa de origen — `reading_quarantine.repair_normalizar` llamaba a `reparar()` sin recuperadores, así que la fuente por ISBN (`recuperador_ttl`) no se usaba nunca.

## Cambios (rama fix/titulo-vacio-recuperador)
- `scripts/reading_quarantine.py`: pasa `recuperador_ttl()` a `reparar()` (variable `RECUPERADORES` para tests).
- `tests/test_reparar_en_origen.py`: test de que la cuarentena pasa la fuente al reparador.
- `.ci/PENDIENTES.md`: líneas 7, 74, 81 y 118 en [x]; 76 con nota parcial.

## No comprobado / pendiente
- Que todostuslibros devuelva un título válido para 9781329655430 (sin red en este ensayo): si no, seguirá en cuarentena legítima.
- Que #2345 (DIRTY) se reconstruya y fusione; hasta entonces las 3 siguen en main.
- Tests de cuarentena y CI de la PR: ver estado de la PR.
