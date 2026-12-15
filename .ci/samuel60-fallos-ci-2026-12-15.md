# Causa raíz de fallos de CI, 8–15/12/2026 (samuel60)

Solo lectura: no se ha tocado `.github/workflows` ni Cloudflare. Datos: caché de `.ci/medir-actions.py` (PR #2313, aún abierta; el script de este informe lee su caché en `%TEMP%`) más una consulta de jobs por cada uno de los 147 runs y `gh run view --log-failed` de los 192 runs fallidos de los dos workflows. Script reutilizable: `python -X utf8 .ci/samuel60-agrupar-fallos.py [--bajar]` (cachea logs en `%TEMP%/samuel60-logs`). Sin secretos.

## 1. Los 147 runs «failure sin jobs»

**Comprobado: 107 de 147 sí tienen jobs.** La caché de la medición (#2313) los dejó vacíos; no son fallos de arranque. Solo **40 no tienen jobs** (la API devuelve `jobs: []`, sin log ni anotaciones).

| Grupo | Runs | Verdad |
|---|---:|---|
| Required merge gate en PR (los «32») | 32 | 4 sin jobs; 28 con jobs (12 «SonarCloud no suspenda» + «contratos pasaran», 9 «Run Python contracts», resto pasos reales) |
| Recommendations browser QA push/dispatch | 26 | todos con jobs; falla «Validate reading catalogue and fixture interactions» |
| Catalogue failure resilience push | 13 | todos con jobs; falla «Run controlled market and script failures» |
| Post-deploy deep audit workflow_run | 12 | todos con jobs; fallan pasos de auditoría real |
| Resto (Reflow, Pa11y, Lighthouse, etc.) | 64 | 36 sin jobs, 28 con jobs |

Los **40 sin jobs** tienen todo en común: evento `pull_request`, actor `github-actions[bot]`, rama `automation/radar-clock-*` (PR #2067, #2070, #2109 y una más), 11 workflows a la vez en el mismo segundo (11 el 9/12 13h, 11 el 10/12 09h, 11 el 10/12 10h, 7 el 11/12 11h). Un solo commit por tanto; los otros 10 workflows del mismo SHA acabaron en éxito. **Ninguno desde el 11/12.** Ni sintaxis ni concurrency: el mismo workflow y la misma rama funcionan a la vez en el resto de SHA. Causa exacta: **no determinada** (sin log ni anotaciones). Hipótesis compatible: PR abierta con `GITHUB_TOKEN` en `radar-clock-refresh.yml` (el propio script lo documenta: ese token no lanza la CI normal). No verificado.

## 2. Recommendations browser QA (92 fallos) y Post-deploy deep audit (100)

Ventana 8–15/12. Primera línea de error real del log, agrupada.

| Causa (primera línea) | Casos | Clase | Estado | Comprobado |
|---|---:|---|---|---|
| PD: `release marker unavailable … HTTP 404` | 31 | espera de otra pieza / infra (marcador de producción no publicado) | **vigente** (último 15/12) | sí: 28 con Deploy Pages en éxito, 21 sin éxito posterior del mismo SHA, 10 sí; todos `workflow_run` |
| PD: `/prensa` | 25 | web o test, sin diagnosticar | no vigente (último 12/12) | solo agrupado |
| PD: `HTTP entry did not upgrade to HTTPS` | 11 | infra / Cloudflare | no vigente (9/12 03–08h) | solo agrupado |
| PD: awards `/premios` fuera del resultado | 7 | web/test | no vigente (9–10/12) | solo agrupado |
| PD: radar publicado desfasado 6, ICS UID 4, submenú 4, `semantic metadata drift` 8 | 22 | real/ datos | no vigente salvo drift (hasta 14/12) | solo agrupado |
| PD: Pagefind `fetching …pf_fragment` | 3 | infra / red | puntual (hasta 15/12) | sí, el propio log reintenta |
| PD: `KeyError: 'sourceFile'` (build-editoriales) | 1 | real | no vigente | sí |
| RB: `N estrecho: enlaces de menos de N px` | 20 | test/real de web | no vigente (12–13/12) | solo agrupado |
| RB: `N consultas sin paridad` | 12 | real de datos | hasta 14/12 | solo agrupado |
| RB: `locator.waitFor … '.dp-guia-boton'` en `/recomendaciones/autores/` (1280 y 390 px) | 10 (14 runs con la cadena) | **fallo real de la web, probable regresión** | **vigente** (14/12 22:40 → 15/12 12:48) | sí: siempre y solo esa página; primer fallo en el SHA `f7233f05` (#2262, «el índice usa el mismo componente que autores»); las demás páginas del recorrido pasan |
| RB: recorrido de sellos distinto del esperado | 8 | web/test | no vigente (12–13/12) | solo agrupado |
| RB: primera tarjeta empieza a N px / baja | 10 | test frágil de maquetación | no vigente | solo agrupado |
| RB: avisos «Unable to reserve cache» | 13 | infra benigna (aviso de caché) | puntual | sí, **no es la causa**: la causa real de esos 13 runs no se extrajo |
| RB: resto (etiqueta de edad, ficha de sello, hash de página, timeouts sueltos) | ~19 | mezcla | no vigente | solo agrupado |

PD = Post-deploy deep audit, RB = Recommendations browser QA. El 58 % y el 33 % salen de runs de `push` y `workflow_run` sobre main; 60 de 92 y 91 de 100.

## 3. PR de código

**No hay PR de código.** Las dos causas vigentes con más de 3 casos no cumplen «arreglo claro y de método en scripts/tests»:
- `.dp-guia-boton` en `/recomendaciones/autores/` es una regresión probable de `scripts/build-reading-catalogue.py` (#2262), pero hay que reconstruir la página para ver qué falta; no se ha hecho. Un test dirigido sin diagnóstico sería adivinar.
- `release marker 404` depende del orden deploy/auditoría (workflow): propuesta abajo.

## 4. Propuestas para después del 18/12 (tocan workflows)

1. `postdeploy-deep-audit.yml`: no disparar (o esperar con tope largo) hasta que `/_release/<sha>.json` responda 200; hoy `assertProductionRelease` reintenta 8 veces (~42 s). Medir antes cuántos 404 acaban en 200 con 3–5 min.
2. `radar-clock-refresh.yml`: los 40 sin jobs no se repiten desde el 11/12; solo confirmar que sigue así.
3. Corregir la medición de #2313: la caché de jobs dejó 107 runs vacíos; recalcular el «sin jobs» (en #2313 son 40, no 147).

## Pendiente

- Diagnosticar `.dp-guia-boton` en autores (rojo real de RB en main).
- Causa real de los 13 runs de RB con aviso de caché y de los ~19 sueltos.
- Causa exacta de los 40 sin jobs (no hay log).
