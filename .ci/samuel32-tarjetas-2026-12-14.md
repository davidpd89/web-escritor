# samuel32 · tarjetas del catálogo · 2026-12-14

## Cambios
- `format_box(compact=True)`: tapa dura y blanda en UNA fila «Tapa dura / blanda · x € / y €» (guion si falta uno; cada precio es un enlace con `data-purchase-format`; -X % rojo junto a su precio). Ficha sin cambios.
- `byline`: editorial y páginas en una línea con puntos suspensivos y texto completo en `title`.
- CSS (`reading-catalogue.css` v98→v99): portada en caja fija con `object-fit:contain`, bloque de precios abajo (`margin-top:auto`), fila de precios de altura fija.
- Botón compartir: revisado (44 px, `aria-label`, `title`), sin cambios necesarios tras #2250.
- Test: `test_reading_formats.py` con 2 pruebas nuevas; `test_missing_formats_link_to_their_store...` ajustado: en la tarjeta un formato sin precio no ocupa hueco (regla de #2255 + David 14/12), solo la ficha lleva el enlace a tienda. Ese test ya fallaba en main.

## Comprobado (local)
- #2250 y #2255 MERGED. Rebase sobre origin/main hecho.
- `tests.test_reading_formats`: 14 tests; el único fallo (arriba) corregido y verificado aislado.
- `check-asset-versions.py --solo-versionado`: OK (reading-catalogue.css?v=100).
- Catálogo regenerado en local; QA con servidor local: `catalogue-filter-matrix` PASS, `catalogue-sequence-fuzz` PASS, `catalogue-device-matrix` PASS (11 perfiles; requirió generar `page-order.generated.js` en el worktree).
- Medidas 390 y 1440: filas de tarjetas de igual altura, byline de 17 px (una línea) en todas.
- Capturas: `.ci/samuel32-tarjetas-capturas-2026-12-14/` (antes/despues, 390x844 y 1440).

## Pendiente
- CI de la PR y fusión (auto-merge). No comprobado en producción.
- La suite completa de tests Python no se ha relanzado entera (solo el módulo de formatos).

## Prompt para sesión nueva
«Repo C:\GIT\web-escritor. Lee .ci/samuel32-tarjetas-2026-12-14.md y confirma que la PR de tarjetas está fusionada y verifica en producción (/recomendaciones/ a 390 y 1440).»
