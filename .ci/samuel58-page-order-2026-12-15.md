# samuel58: page-order en trozos (2026-12-15)

Contexto: `.ci/samuel56-rendimiento-vivo-2026-12-15.md` (PR #2312): `assets/page-order.generated.js` (~1,2 MB comprimido) se cargaba entero en fichas, autores, sellos, géneros e índice solo para el pie «Anterior · Siguiente».

## Cambio
- `scripts/build-page-order.py`: `assets/page-order.generated.js` pasa a ser un manifiesto de ~1 KB (familias, totales, nº de trozos) y los vecinos van en 512 ficheros `recomendaciones/page-order/NNN.js`, repartidos por hash FNV-1a (UTF-16) de la ruta. Cada entrada: familia, posición, anterior (ruta, título), siguiente (ruta, título).
- `assets/v1-editorial-interior-v4.js`: `buildSiblingPager()` calcula el mismo hash y carga solo su trozo. Mismo DOM, mismos enlaces, mismo «N de M». Sin tocar CSS ni aspecto.
- Opción descartada: incrustar vecinos en el HTML; el orden se calcula a partir del HTML ya generado, y reescribirlo rompería los `--check` de los builders de páginas.
- `recomendaciones/page-order/` está en `.gitignore` y en `GENERADOS` de `materializar_generados.py` (ya cae dentro de las rutas `recomendaciones` de la caché de CI y del árbol publicado). Sin tocar workflows ni acciones.
- Bump: `v1-editorial-interior-v4.js` 16 → 17 con `scripts/bump-asset-version.py`, hecho tras `git rebase origin/main` (#2302 sigue abierta y sube versión de otros assets).

## Pesos
- Antes (dato del encargo, informe samuel56): ~1,2 MB comprimido, cargado entero por página.
- Después, comprobado sobre una muestra local de 3374 fichas (copia de páginas antiguas de la copia principal; NO es el catálogo actual de ~26 000 libros): manifiesto 924 B (no lo carga ninguna página); 512 trozos, máx. 6 KiB sin comprimir, ~1,2 MB en total repartido; cada página descarga 1 trozo.
- Pendiente: medir el máximo real con el catálogo completo (lo hará Actions al regenerar). Extrapolación (~350 B/entrada, ~30 000 entradas/512): ~20 KiB sin comprimir por trozo, ~7 KiB comprimido. El test limita cada trozo a 64 KiB.

## Verificaciones
- Comprobado: `tests/test-page-order.py` (con `PAGE_ORDER_ROOT` apuntando a la muestra local): vecinos antiguos = nuevos para todas las fichas de la muestra y una familia sintética con acentos; tamaño máximo por trozo (incluido caso peor de 30 000 fichas con títulos de 160 caracteres); hash JS = hash Python (node, con ñ y japonés). `build-page-order.py --check` OK.
- Comprobado: `pytest` de `test_materializar_generados`, `test_arbol_publicado`, `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas` (69 passed).
- Pendiente: regeneración en Actions con el catálogo completo y la CI de la PR (no se espera). No se ha probado el pie en navegador real; el DOM es idéntico por construcción.
- Riesgo: si #2302 se fusiona antes, `scripts/asset-version-hashes.json` y `check-asset-versions.py` pueden tener conflicto trivial de líneas contiguas; rehacer el bump (`python scripts/bump-asset-version.py v1-editorial-interior-v4.js 17`).

## Continuar
Prompt: «Repo web-escritor, rama samuel58/page-order-trozos (PR del informe .ci/samuel58-page-order-2026-12-15.md): comprueba el resultado de la regeneración en Actions (máx. por trozo con el catálogo real) y resuelve conflictos de bump si #2302 se fusionó.»
