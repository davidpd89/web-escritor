# Conciliar `.ci/pendientes/revisar-17-12/` con el estado real (24/12/2026)

La carpeta tenía 58 ficheros: 57 filas y `_seccion.md`. 56 filas cerradas (fichero borrado) y 1 abierta (026). `_seccion.md` se queda porque la sección aún tiene una fila.
Pruebas: estado de las PR con `gh pr view`, ficheros y código con `git ls-tree`/`git grep` en origin/main (fetch del 24/12) y producción con `curl`.

## Tabla

| Fila | Resultado | Prueba |
|---|---|---|
| 001 medir CI pre-push | cerrada | La medición está hecha y su resultado (hipótesis no confirmada) está en la fila; la sustituyen `.ci/actions-cuello-2026-12-16.md` y ADR 0009. `medir-ci-prepush-2026-12-16.md` no está en main |
| 002 CI descongelada | cerrada | #2250 y #2255 MERGED; `.ci/actions-cuello-2026-12-16.md` en main |
| 003 Codex sin cuota | cerrada | #2302 MERGED; `qa/recorrido-bugs-movil.mjs` en main (#2370 MERGED) |
| 004 informe cuello botella | cerrada | `.ci/cuello-botella-ci-2026-12-14.md` y `.ci/medir-ci.py` en main |
| 005 #2277 reflow | cerrada | #2277 y #2280 MERGED; ADR 0009 (#2366 MERGED) |
| 006 carga lote 2 HTTP 422 | cerrada | #2284 y #2407 MERGED; `.ci/verificacion-carga-2026-12-17.md` |
| 007 cuarentena lote 1 | cerrada | #2281 y #2269 MERGED; nota verificada del 23/12 (la del título vacío sigue en cuarentena, que es lo correcto) |
| 008 tarjeta catálogo | cerrada | #2301 MERGED |
| 009 bonificaciones Afiliados | cerrada (David, informativa) | Mirado el 23/12 con sesión: KU 3 € acreditados; Audible 0 € |
| 010 lección numeración | cerrada | Lección ya aplicada; no hay nada que arreglar |
| 011 fotos de autor lote 3 | cerrada | #2286 y #2407 MERGED; #2285 CLOSED (sustituida) |
| 012 sellos finos noindex | cerrada | #2306 MERGED; `curl …/recomendaciones/editoriales/adn-alianza-de-novelas/` → `noindex,follow`; `tests/test_reading_publisher_thin.py` en main |
| 013 orden de claves | cerrada | `reading_catalogue_store.save(path, data)` sin parámetro y `dumps` con `sort_keys=True` (origin/main) |
| 014 sellos >60 caracteres | cerrada | `scripts/reading_catalogue_publishers.py`: `NOMBRE_MAX = 120`, `SLUG_MAX = 60` |
| 015 QA en vivo samuel50 | cerrada | `.ci/samuel50-qa-vivo-2026-12-15.md` en main |
| 016 pagefind 404 | cerrada | Falso positivo: `https://davidportodiaz.com/pagefind/pagefind.js` → 200; `.ci/samuel51-pagefind-2026-12-15.md` |
| 017 medir Actions | cerrada | `.ci/samuel52-medir-actions-2026-12-15.md` en main |
| 018 arquitectura GPT | cerrada | Sustituida por ADR 0008 (#2350) y ADR 0009 (#2366), los dos MERGED y en `docs/decisiones` |
| 019 QA clics escritorio | cerrada | `qa/recorrido-clics-escritorio.mjs` y `.ci/jefe19-clics-escritorio-2026-12-16.md` en main |
| 020 auditoría SEO | cerrada | `.ci/samuel54-seo-vivo-2026-12-15.md` y `.ci/samuel55-fichas-vivo-2026-12-15.md` en main; #2299 y #2306 MERGED |
| 021 rendimiento en vivo | cerrada | `.ci/samuel56-rendimiento-vivo-2026-12-15.md`; cada derivada tiene su fila (024, 025, 026) |
| 022 sinopsis cortadas | cerrada | #2311 MERGED; `scripts/reading_sinopsis_corte.py` en main |
| 023 disco C lleno | cerrada | `.ci/disco-c-2026-12-16.md` en main |
| 024 trocear page-order | cerrada | #2314 MERGED; `scripts/build-page-order.py` y `tests/test-page-order.py` |
| 025 LCP portadas | cerrada | `.ci/samuel59-lcp-portadas-2026-12-15.md`; #2316 MERGED |
| 026 primera búsqueda | **abierta** | Las pestañas se resolvieron con #2828 (verificado en producción el 24/12) y el índice se aligeró con #2744. Falta medir en real la primera búsqueda escrita: no hay medidor en `qa/` |
| 027 informe #2313 | cerrada | #2313 CLOSED; la medición vive en `.ci/medir-actions.py` y `.ci/medir-actions-7d.py` (main) |
| 028 fallos sin jobs | cerrada | `.ci/samuel60-fallos-ci-2026-12-15.md`; derivadas cerradas (#2317 MERGED, fila 035) |
| 029 GPT High uno a uno | cerrada | Sustituida por ADR 0008/0009 (#2350 y #2366 MERGED) |
| 030 content-indexes 40 min | cerrada | Ya no es obligatorio (`config/checks-requeridos.json`, ADR 0009) |
| 031 #2306 rojo | cerrada | #2306 MERGED |
| 032 samuel61 content-indexes | cerrada | Igual que la 030 |
| 033 rojo RB guía | cerrada | #2317 MERGED |
| 034 corregir #2313 | cerrada | #2313 CLOSED; `.ci/medir-actions*.py` en main |
| 035 release marker | cerrada | `qa/production-release-marker.mjs`: `RELEASE_MARKER_DEADLINE_MS` (5 min) |
| 036 preconnect portadas | cerrada | #2316 MERGED; en producción la portada y la ficha sirven `<link rel="preconnect" href="https://davidpd89.github.io">`; `tests/test-portadas-preconnect.py` |
| 037 falsos negativos sinopsis | cerrada | #2311 MERGED |
| 038 #2314 page-order | cerrada | #2314 MERGED |
| 039 #2302 dirty | cerrada | #2302 MERGED |
| 040 PD /prensa | cerrada | #2142 y #2317 MERGED; lo de «hash ≠ página» sigue en la 042 |
| 041 selectores muertos guía | cerrada | `tests/test_guia_selectores_vivos.py` y `.ci/jefe19-guia-selectores-muertos-2026-12-16.md` en main |
| 042 hash ≠ página | cerrada (no reproducible) | `.ci/hash-pagina-fuzz-2026-12-16.md`: no se reproduce en 60×20 pasos |
| 043 cuota 15/12 | cerrada | Obsoleta: los trabajadores ya no existen |
| 044 #2314 copy tildes | cerrada | #2314 MERGED |
| 045 #2285 fotos | cerrada | #2285 CLOSED (sustituida); #2286 MERGED |
| 046 arquitectura CI | cerrada | ADR 0008 y 0009 en `docs/decisiones`; #2350 y #2366 MERGED |
| 047 #2314 v1-shell | cerrada | #2314 MERGED |
| 048 mínimo de autores | cerrada | Decisión tomada (se queda en 2) |
| 049 b6 sellos existentes | cerrada | #2376 y #2378 MERGED; los 102 libros son de 4 sellos excluidos (`.ci/verificacion-carga-2026-12-17.md`) |
| fusion-024 catálogo móvil | cerrada | #2820 MERGED; QA_SOLO=filtros en producción dio 0 hallazgos (nota del 24/12) |
| fusion-025 enganchar clics | cerrada | `scripts/bugs_web.py` tiene `LECTORES['escritorio']` y `bugs-web-nocturno.yml` lanza `recorrido-clics-escritorio.mjs` |
| fusion-026 b6 | cerrada (duplicada) | Duplicada de la 049 |
| fusion-027 sellos_refresh | cerrada | `sellos_refresh` en `refresh-reading-catalogue.py` y `editoriales_desde_libros.py`; las decisiones las tomó el jefe el 23/12 (David puede revocarlas) |
| 18-12 3 bugs conocidos | cerrada | #2370 MERGED; la hoja de género se retiró en #2695 (MERGED) |
| 18-12 pestañas lentas | cerrada | #2828 MERGED; verificado en producción el 24/12 |
| 18-12 tarea local recorrido | cerrada | `scripts/install-recorrido-bugs-movil-task.ps1` en main; el jefe registró la tarea el 23/12 (#2802 MERGED) |
| 18-12 tarjeta Ficha | cerrada | Decisión de diseño documentada; #2370 MERGED |

## Lista de David

- 009: Audible dio 0 € (la prueba no se acreditó) y KU sí acreditó 3 €. Solo es información; se puede revisar en Afiliados si quiere.
- fusion-027: el jefe decidió el 23/12 dejar el mínimo de autores en 2 libros y mantener fuera los 4 sellos excluidos. David puede revocarlo.

## Pendiente

- Fila 026: hay que crear un medidor de la primera búsqueda escrita (como `qa/medir-primer-toque.mjs`) y medir en producción. Si pasa de 1 s de hilo bloqueado, refactorizar `reading-catalogue.js`. No es una tarea pequeña, así que no la toqué aquí.
- No encontré ningún fallo pequeño abierto que no sea visual, así que no hay PR de arreglo aparte.

## Verificación local y CI

- `python scripts/puerta_previa.py --lista`: le afectan 2 contratos (`test_pendientes_por_fichero.py` y `test_validate_fija_route_ages.py`): 37 passed.
- Batería previa a push (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 54 passed.
- `pendientes_indice.py --comprobar`: 143 entradas en 14 secciones, todas válidas.
- Al empujar, el último run completado de «Contratos en main tras fusionar» estaba en failure (51459246503, 6fd49aca8) y había otro en curso (51483739949). La PR va con auto-merge, que espera a los checks obligatorios. El seguimiento lo hace el jefe.
