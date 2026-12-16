# Buscador: primera búsqueda sin DOM de las tarjetas ocultas (16/12/2026, noche)

Continuación de la PR #2383 (`b6/buscador-dom`), que ya traía el arreglo. Detalle del cambio y de la paridad: `.ci/b6-buscador-dom-2026-12-16.md`.

## Cambio (ya en la PR)
`assets/reading-catalogue.js`: cada libro es un registro de datos (`Card` con `dataset` plano y texto normalizado bajo demanda). El filtrado, el orden, las facetas y los recuentos van sobre los datos. Solo hay `<li>` para la página visible (unas 24 tarjetas), y se crean al paginar (`elementOf` + `grid.replaceChildren`). El marcado de la tarjeta no cambia. Bump `reading-catalogue.js` v96 → v97 (plantilla + `TRACKED_ASSETS`; `check-asset-versions --solo-versionado` OK).

## Medido esta noche (traza real con Playwright; móvil 390x844, 4G emulada 9 Mbps/170 ms, CPU x4)
`PLAYWRIGHT_PATH=<playwright 1.62> node scripts/medir-buscador-indice.mjs https://davidportodiaz.com 1 <js>`: producción con el JS interceptado (mismos datos, solo cambia el JS), A/B alternado, 3 pasadas por variante, búsqueda «quijote».

| Métrica | main (v96) | PR (v97) |
|---|---|---|
| TBT de la primera búsqueda | 12.413 / 10.315 / 9.777 ms (mediana **10,3 s**) | 3.120 / 3.819 / 3.797 ms (mediana **3,8 s**) |
| Tiempo hasta el resultado | 13.067 / 9.705 / 9.494 ms (mediana 9,7 s) | 3.092 / 3.882 / 3.647 ms (mediana 3,6 s) |
| LCP en frío | 4.528 / 2.216 / 2.616 ms (mediana 2,6 s) | 2.256 / 3.236 / 2.496 ms (mediana 2,5 s) |
| TBT en frío | 1.739 / 1.372 / 2.098 ms | 1.424 / 2.435 / 1.695 ms |
| Resultado | 21 libros (3/3) | 21 libros (3/3) |

Conclusión: la primera búsqueda bloquea unas 2,7 veces menos (−6,5 s de TBT). El LCP y la carga en frío se quedan igual: la diferencia está dentro del ruido. Coincide con la medida de b6 (10,3 → 3,3 s).

## Comprobado
- pytest `test_reparar_en_origen`, `test_check_reading_data_cobertura` y `test_gh_listas`: OK. `tests/test-busqueda-iniciales.mjs` y `test-busqueda-simbolos.mjs`: OK. `node --check` del JS: OK.
- La paridad de 48 casos con 0 diferencias (main vs PR) ya se hizo en b6; no la he repetido.

## Fallos / no comprobado
- `tests/test_catalogue_index.py` da 5 errores en local: «portada local inexistente», porque el worktree es sparse y excluye `assets/reading-covers/`. Es del entorno, no del cambio; lo corre la CI.
- QA de navegador del catálogo (`qa/reading-catalogue-browser.mjs`, `reading-catalogue-v2-browser.mjs`, paginación, facetas): no las he corrido en local. Necesitan el sitio materializado (`recomendaciones/`, unas 26.000 páginas) y el disco C solo tiene 6,7 GB libres. Las corren «Humo de navegador» (puerta) y Recommendations browser QA en la CI de la PR.
- Lighthouse completo: no. Se usó la medición Playwright equivalente (LCP + longtasks).

## Pendiente
- Veredicto de la CI de la PR #2383 (auto-merge squash ya activado). Lo sigue el jefe.
