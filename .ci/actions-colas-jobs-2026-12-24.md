# Actions, últimos 3 días (21-24/12): colas, jobs lentos y rojos repetidos — 24/12/2026

Tarea del jefe. Medido con `python scripts/consumo_actions.py --dias 3 --jobs --medidas --datos …` (ampliado en esta PR) a las 00:40 UTC del 24/12.

## Totales

- 4.849 runs; 63.560 min de job (success 46.760 · cancelled 10.013 (16 %) · failure 6.787). 301 runs sin detalle (403 secundario de GitHub por el volumen de llamadas; ver fila «medir-actions»).
- Required merge gate (PR): 448 runs en 248 ramas, 25.107 min de job, 158 cancelados, 61 rojos.
- Cola de los jobs de la puerta: p50 ≈ 5 min, **p90 ≈ 45-52 min** (saturación de los 20 runners).

## Tabla de medidas (jobs con ≥100 min de runner; minutos)

| workflow | job | jobs | min runner | cola p50 | cola p90 | dur p50 | dur p90 | conclusiones |
|---|---|---|---|---|---|---|---|---|
| Required merge gate | Contratos Python (1/3) | 305 | 3812 | 5.8 | 49.6 | 13.3 | 20.7 | success:163 cancelled:110 failure:32 |
| Required merge gate | Contratos Python (3/3) | 305 | 3787 | 5.6 | 51.6 | 13.5 | 20.2 | success:173 cancelled:107 failure:25 |
| Required merge gate | Contratos Python (2/3) | 305 | 3770 | 5.1 | 45.8 | 12.9 | 20.5 | success:169 cancelled:113 failure:23 |
| Check content indexes | content-indexes (catalogo) | 304 | 3543 | 5.1 | 31.9 | 10.5 | 22.2 | success:251 cancelled:46 failure:7 |
| Check content indexes | content-indexes (paginas) | 304 | 3508 | 5.1 | 32.6 | 9.5 | 22.3 | success:246 cancelled:47 failure:11 |
| Check content indexes | content-indexes (general) | 303 | 3196 | 4.3 | 29.0 | 8.2 | 20.0 | success:255 cancelled:42 failure:6 |
| Required merge gate | Evidencia de publicación (3/3) | 305 | 2857 | 5.0 | 48.5 | 7.9 | 19.1 | success:198 cancelled:101 failure:6 |
| Required merge gate | Comprobaciones del artefacto | 305 | 2799 | 4.7 | 50.8 | 9.4 | 14.1 | success:201 cancelled:100 failure:4 |
| Required merge gate | Construir generados | 417 | 2798 | 0.3 | 13.8 | 1.4 | 15.6 | success:328 cancelled:62 failure:27 |
| Required merge gate | public-artifact-contract | 390 | 2447 | 0.3 | 43.0 | 5.8 | 7.6 | success:289 cancelled:101 |
| Required merge gate | Evidencia de publicación (2/3) | 305 | 1966 | 5.5 | 50.2 | 6.0 | 8.8 | success:209 cancelled:94 failure:2 |
| Deploy Pages | build | 158 | 1958 | 1.9 | 27.1 | 12.5 | 28.1 | cancelled:88 success:70 |
| Generados en main | Construir y guardar los generados | 228 | 1729 | 0.7 | 23.0 | 9.2 | 15.8 | success:223 cancelled:5 |
| Contratos en main tras fusionar | Contratos en main (bash scripts/run-python-contracts.sh todos 2/2) | 59 | 1685 | 7.6 | 21.2 | 26.4 | 38.9 | success:55 failure:4 |
| Reading catalogue intake | intake | 18 | 1596 | 11.5 | 232.7 | 18.8 | 199.1 | success:12 failure:3 cancelled:3 |
| Recommendations browser QA | recommendations | 64 | 1571 | 1.9 | 29.3 | 23.9 | 44.8 | failure:37 cancelled:27 |
| Contratos en main tras fusionar | Contratos en main (bash scripts/run-python-contracts.sh todos 1/2) | 59 | 1438 | 7.2 | 26.4 | 24.7 | 32.2 | success:52 failure:6 cancelled:1 |
| Post-deploy deep audit | production-parity | 58 | 1161 | 1.1 | 14.1 | 19.4 | 29.8 | success:53 failure:3 cancelled:2 |
| Sitewide Reflow QA | reflow shard 3/4 | 44 | 1094 | 10.3 | 24.2 | 25.4 | 30.2 | failure:25 success:17 cancelled:2 |
| Sitewide Reflow QA | reflow shard 0/4 | 44 | 1089 | 9.4 | 24.1 | 24.7 | 28.3 | failure:42 cancelled:2 |
| Sitewide Reflow QA | reflow shard 1/4 | 44 | 1058 | 11.0 | 24.7 | 23.3 | 29.9 | failure:22 success:19 cancelled:3 |
| Deploy Pages | indexnow | 108 | 1058 | 0.1 | 8.9 | 2.6 | 22.8 | success:69 cancelled:39 |
| Sitewide Reflow QA | reflow shard 2/4 | 44 | 1043 | 9.1 | 21.0 | 22.8 | 29.4 | failure:24 success:18 cancelled:2 |
| Required merge gate | Humo del catálogo | 188 | 843 | 0.5 | 39.6 | 4.9 | 6.5 | success:91 cancelled:79 failure:18 |
| Reading catalogue intake | contratos | 18 | 675 | 2.3 | 29.0 | 45.7 | 45.8 | success:16 cancelled:2 |
| Lighthouse CI | lighthouse | 55 | 543 | 7.4 | 18.6 | 8.0 | 18.0 | success:53 cancelled:2 |
| Contratos en main tras fusionar | Contratos en main (bash scripts/run-node-contracts.sh) | 59 | 535 | 6.8 | 21.5 | 7.6 | 17.0 | success:59 |
| QA de la carcasa pública | Carcasa pública (analítica, CSP, alcance del runtime) | 51 | 508 | 3.6 | 27.5 | 3.9 | 23.4 | success:36 cancelled:15 |
| Higiene del repositorio | gitleaks | 26 | 482 | 0.2 | 22.1 | 20.2 | 20.2 | cancelled:19 success:7 |
| Accessibility baseline (Pa11y) | pa11y shard 2/4 | 52 | 469 | 6.6 | 22.7 | 7.0 | 17.2 | success:48 cancelled:4 |
| Accessibility baseline (Pa11y) | pa11y shard 0/4 | 52 | 450 | 7.9 | 27.3 | 7.0 | 16.7 | success:49 cancelled:3 |
| Accessibility baseline (Pa11y) | pa11y shard 1/4 | 52 | 446 | 6.7 | 25.1 | 7.0 | 15.5 | success:48 cancelled:4 |
| Accessibility baseline (Pa11y) | pa11y shard 3/4 | 52 | 445 | 7.4 | 28.7 | 7.0 | 14.1 | success:48 cancelled:4 |
| Sitewide console errors QA | sitewide-console-errors | 28 | 420 | 14.2 | 34.9 | 11.5 | 17.8 | success:19 cancelled:9 |
| Deploy Pages | deploy | 108 | 322 | 0.1 | 14.3 | 3.4 | 6.1 | success:69 cancelled:39 |
| Visual regression | Compare against committed baselines | 188 | 321 | 0.0 | 7.4 | 1.7 | 2.2 | success:134 cancelled:36 failure:18 |
| Small UI gaps audit (advisory) | Small UI source findings (advisory) | 19 | 297 | 4.8 | 26.1 | 16.8 | 21.0 | success:16 cancelled:3 |
| CodeQL | analizar (python) | 84 | 271 | 4.5 | 24.4 | 3.1 | 3.7 | success:83 cancelled:1 |
| Post-deploy deep audit | static-regression | 6 | 252 | 22.2 | 50.3 | 60.3 | 60.3 | cancelled:6 |
| QA de main (orquestador, sombra) | Selección de QA (sombra) | 203 | 240 | 0.3 | 13.0 | 1.0 | 1.2 | success:201 cancelled:2 |
| Check content indexes | plan / plan | 342 | 233 | 1.5 | 17.0 | 0.5 | 0.7 | success:306 cancelled:36 |
| Visual regression | plan / plan | 382 | 228 | 0.8 | 15.4 | 0.5 | 0.7 | success:351 cancelled:31 |
| Regenerar PR #2689 | regenerar | 5 | 225 | 0.2 | 5.8 | 50.1 | 52.7 | success:4 failure:1 |
| Bypass usado | comprobar | 228 | 221 | 0.5 | 27.7 | 0.1 | 0.2 | success:222 cancelled:6 |
| Marcadores de salto de CI | Marcadores de salto de CI | 473 | 207 | 0.4 | 13.2 | 0.2 | 0.4 | success:422 cancelled:51 |
| Catalogue failure resilience (advisory) | Catalogue controlled failures (advisory) | 24 | 200 | 13.7 | 69.4 | 2.9 | 17.2 | success:18 cancelled:5 failure:1 |
| Cross-engine smoke | smoke | 28 | 195 | 5.8 | 44.8 | 4.0 | 14.7 | success:25 cancelled:3 |
| CodeQL | analizar (javascript-typescript) | 84 | 177 | 3.3 | 25.7 | 2.1 | 2.4 | success:83 cancelled:1 |
| Check content indexes | Esperar a la construcción de la puerta | 47 | 168 | 0.2 | 22.7 | 0.5 | 10.8 | success:26 cancelled:21 |
| Global discoverability closure QA | contracts | 7 | 161 | 16.2 | 34.7 | 25.2 | 25.3 | cancelled:5 success:2 |
| CodeQL | analizar (actions) | 84 | 148 | 2.8 | 20.5 | 1.2 | 1.3 | success:82 cancelled:2 |
| Regenerar PR #2635 | regenerar | 4 | 143 | 19.1 | 38.3 | 33.2 | 41.6 | success:4 |
| Post-deploy deep audit | production-focus-contract | 58 | 127 | 1.2 | 8.8 | 1.8 | 2.3 | success:57 cancelled:1 |
| Live production PWA QA | live-production-pwa | 74 | 125 | 0.1 | 5.9 | 1.1 | 1.5 | success:67 cancelled:7 |
| Post-deploy deep audit | production-cross-engine | 55 | 111 | 0.1 | 7.5 | 1.4 | 2.5 | success:52 cancelled:3 |
| Research editoriales — offline regression | research-unit-tests | 78 | 103 | 0.7 | 7.5 | 0.6 | 2.0 | success:62 cancelled:16 |

## Top 10 jobs por minutos de runner
 jobs por minutos de runner

1. Required merge gate / Contratos Python (1/3): 3812 min en 305 jobs
2. Required merge gate / Contratos Python (3/3): 3787 min en 305 jobs
3. Required merge gate / Contratos Python (2/3): 3770 min en 305 jobs
4. Check content indexes / content-indexes (catalogo): 3543 min en 304 jobs
5. Check content indexes / content-indexes (paginas): 3508 min en 304 jobs
6. Check content indexes / content-indexes (general): 3196 min en 303 jobs
7. Required merge gate / Evidencia de publicación (3/3): 2857 min en 305 jobs
8. Required merge gate / Comprobaciones del artefacto: 2799 min en 305 jobs
9. Required merge gate / Construir generados: 2798 min en 417 jobs
10. Required merge gate / public-artifact-contract: 2447 min en 390 jobs


## Rojos repetidos (misma firma) y arreglo

Los «Exigir que…», «Todos los grupos en verde» y «Aggregate shard results» son agregadores: su causa es la del job de abajo.

| firma | veces | causa (log) | arreglo permanente | estado |
|---|---|---|---|---|
| Recommendations QA / «Validate reading catalogue…» | 36 (31 en main) | `catalogue-facet-count-dependent.mjs` sin terminar en 1200 s (job 158971321433); 0 verdes en 64 | presupuesto de pasos/tiempo en el QA; QA de main rojo >24 h a schedule (jefe) | fila nueva + fila 23/12 existente |
| Sitewide Reflow / shards «Run … gate» y «Enforce F.2» | 33+20+18+17+9 (en main) | `target-size failures (5)` (job 158496325552) y hallazgos F.2 | decidir por datos fallo web o umbral viejo; mismo método schedule | fila nueva |
| Contratos Python 1-3/3 / «Run Python contracts» | 32/25/23 (solo PR) | fallos propios de cada PR (varias causas) | puerta_previa antes del push (vigente) | sin fila: no es una sola causa |
| Controlador de fusión / «Pasada del controlador» | 25 (23/12 07:53-11:47) | `el ruleset no es el de config/ruleset-esperado.json: checks quitados ['Required merge gate']`: el detector paró como debía | ruleset = decisión de David; verde desde el 23/12 noche | no tocado |
| Construir generados / «Arquitectura de CI (test de main)» | 19 en 18 ramas | `13 jobs declarados; presupuesto 12` con base vieja | test sobre commit de fusión (jefe, ADR 0008) | fila nueva |
| Humo del catálogo / «Humo de navegador» | 18 (PR, hasta 23/12 09:35) | `page.evaluate: TypeError … reading 'map'` | ya no se repite tras el 23/12 09:35 | sin fila |
| Visual regression | 17 (14 en main) | baselines tras #2774 | ya verde en main (fila 23/12 existente) | — |
| Contratos en main | 6+4 (último 23/12 23:02) | test_catalogue_index (node) y test_comparador_ediciones (KeyError 'offers') | comprobar tras #2838 | fila nueva |

## Jobs lentos: recorte

- **Hecho (esta PR):** `tests/test_atlas_integration_real_catalogue.py` era O(n²) (una llamada a `canonical_links` por libro, cada una indexando ~26.000): 347-456 s y primero en «Contratos más lentos» del shard 2/3. Ahora una sola llamada con una obra por libro y la misma comprobación por libro. Local: el tramo de enlaces en 1,8 s; la comprobación de páginas necesita el HTML generado (la hace Actions).
- Siguientes candidatos medidos (sin tocar): test-public-semantic-references (226-255 s), test_reading_catalogue_geo (186-246 s), test_reading_author_links (322 s en 1/3); content-indexes «Check responsive image policy» 4,5 min y «static reading catalogue … up to date» 3,7 min; «Generate consolidated static release evidence» 7 min (Evidencia 3/3) y 2,9 min (Comprobaciones del artefacto): se genera dos veces.
- Cancelados: 10.013 min (fila «minutos-cancelados»).

## Cambios

- `scripts/consumo_actions.py`: `--medidas` (mediana/p90 de cola y duración por workflow+job, conclusiones, top 10, rojos con la misma firma), `--datos` (atómico) / `--desde-datos`, recogida de jobs en paralelo. Tests en `tests/test_consumo_actions.py` (14 verdes).
- `tests/test_atlas_integration_real_catalogue.py`: recorte O(n²) → O(n), sin perder comprobaciones.
- 6 filas en `.ci/pendientes/actions/` (2026-12-24-*). Ninguna cerrada con x: nada verificado aún en main.

## Comprobado / pendiente

- Puerta local: tests rápidos de la norma + test_check_reading_data_cobertura, test_pendientes_por_fichero, test_scripts_sin_salida_al_importar y test_consumo_actions verdes (58). `puerta_previa.py` (35 contratos) superó los 580 s materializando generados en local, sin veredicto: la cubre Actions.
- Comprobado: medidas y firmas con la API; logs de 7 jobs rojos; tests de consumo_actions en local; el tramo de enlaces del contrato atlas en local.
- Pendiente: tiempos del shard 2/3 en main tras fusionar; Recommendations, Reflow y Contratos en main siguen rojos (filas); cambios de workflow propuestos son del jefe.
