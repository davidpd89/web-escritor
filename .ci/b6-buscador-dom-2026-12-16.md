# b6 · primera búsqueda del catálogo sin DOM por libro (16/12/2026)

## Cambio
`assets/reading-catalogue.js`: cada libro es un registro de datos (`Card`: `dataset` plano igual que el de una tarjeta, texto normalizado perezoso, orden original). La búsqueda, los filtros, las facetas y el orden trabajan sobre los registros; el `<li>` solo se crea (`elementOf`) para las ~24 tarjetas de la página visible y `apply` sustituye los hijos de `.catalogue-grid` por ellas. Ya no se crean 26.125 `<li>`, ni 15 `setAttribute` por libro, ni se recalcula estilo sobre ellos. Extra: `normalize` salta NFD/diacríticos si el texto es ASCII (resultado idéntico).
Bump `reading-catalogue.js` ?v=96 → 97. `tests/test-busqueda-iniciales.mjs`: regex de `compactOf` adaptada a la nueva forma.

## Medido (móvil 390x844, 4G emulada, CPU x4, producción con el JS interceptado: mismos datos, solo cambia el JS)
`node scripts/medir-buscador-indice.mjs https://davidportodiaz.com 1 <js>` alternando A/B, 4 pasadas por variante, «quijote» → 21 libros en todas:
- TBT primera búsqueda: antes 9.820 / 9.654 / 10.864 / 11.116 ms (mediana ~10,3 s); después 3.195 / 3.392 / 3.695 / 2.794 ms (mediana ~3,3 s).
- Tiempo hasta resultado: ~10,3 s → ~3,3 s. Carga en frío (TBT 1,5–1,9 s, LCP ~2,5 s): sin cambio.

## Paridad
`node qa/buscador-paridad-datos.mjs <url> <js> <salida.json>` + `--comparar a.json b.json`: 48 casos (quijote, mayúsculas, tildes, etiquetas HTML, ISBN con y sin guiones, autor, géneros/grupo/formato/edad, precio, fechas, páginas, descuento, valoración, estados, 12 órdenes, paginación, cero resultados) con cuenta, ids y orden de la página, contadores de facetas, chips y estado vacío. JS de main vs JS nuevo: **0 diferencias** (JSON idéntico byte a byte).

## Comprobado
pytest (test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_catalogue_index) OK; tests/test-busqueda-iniciales.mjs 14/14; test-busqueda-simbolos.mjs 4/4; check-asset-versions --solo-versionado OK.
## Pendiente / no comprobado
- QA de navegador completas de `qa/` (catalogue-*, reading-*) no ejecutadas en local (necesitan sitio construido); las corre la CI de la PR. Riesgo conocido: alguna que cuente `[data-catalogue-book]` totales o use `hidden` en tarjetas fuera de página.
- Ruta de reserva (sin índice, tarjetas desde páginas estáticas) cubierta por revisión de código, no por prueba.
- `tests/test-data-reading-dom-multiset.py` falla en colección (FileNotFoundError) también sin mis cambios.
