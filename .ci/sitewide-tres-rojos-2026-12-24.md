# Sitewide Reflow QA: los tres rojos del run 51520905332 (24/12/2026)

Rama `fix/sitewide-tres-rojos`, sobre origin/main 8e74f679.

## Cambios
- a) `qa/lib/css-color.mjs` (nuevo, con `qa/lib/css-color.test.mjs`): pasa `rgb()/rgba()/color(srgb …)/transparent`
  a RGBA numérico y compara con tolerancia 1/255 (también en alfa). `qa/noveris-design-browser.mjs:177` usa
  `assertCssColor` para el marco del mapa (`color(srgb 0.113725 0.309804 0.588235 / 0.5)` = `rgba(29, 79, 150, 0.5)`).
  Búsqueda en `qa/*.mjs`: era la única comparación con una constante `rgba(..., 0.x)` con alfa parcial; el resto
  compara colores opacos o `rgba(0, 0, 0, 0)`, que Chromium sigue serializando en rgb().
- b) `assets/reading-catalogue.css`: `.catalogue-format-intro` + `min-width:0;overflow-wrap:anywhere`. Culpable
  (informe JSON del artefacto `sitewide-reflow-qa-1`): el aviso «¿Aún no tienes Kindle Unlimited/Audible?», ítem flex
  con `min-width:auto` cuyo mínimo de contenido (enlace inline-flex «Pruébalo gratis 30 días ↗») le hacía medir 305-313 px
  en un padre de 256 px a 320x900 con texto al 200 % + espaciado.
- c) `assets/v1-components.css`: `.book-breadcrumb a` + `padding-inline:5px;margin-inline:-5px`. El margen negativo
  compensa el relleno: la maquetación no se mueve y la caja del enlace crece 10 px («DK» 15 → 25 px; alto ya 25 px).
  No se usó `display:inline-block;min-inline-size:24px` porque cambia el alto de línea (el `padding-block` pasaría a contar).

## Verificado (local, Playwright contra davidportodiaz.com con el CSS inyectado)
- /recomendaciones/kindle/ y /recomendaciones/audiolibros/ 320x900 resize-text-200-plus-spacing: scrollWidth 337 → 320.
- /recomendaciones/editoriales/dk/pagina/2/ 390x900: «DK» 17,7x25 → 27,7x25; posiciones de todos los `li` idénticas
  antes y después (sin cambio visual), scrollWidth 390.
- `node --test qa/lib/css-color.test.mjs`: 3/3; contratos nuevos en `tests/test_catalogue_details_enlaces_toque.py` (miga y aviso) + los de padding: 5 pasan.
- Puerta previa: el worktree es sparse (git muy lento) y los contratos que leen otros ficheros no se pueden recoger aquí: los cubre Actions.

## Parado antes del push (norma corta: no empujar con main rojo)
- Último run completado de «Contratos en main tras fusionar» en main: 51536384809 (07:30) = failure.
  `tests/test-ci-pr-concurrency.py`: «crons fuera de la madrugada: ['postdeploy-deep-audit.yml:13']» (cron
  `41 13 * * *`, #2859). Corrido en el worktree sobre la cabeza de main 8e74f679: sigue rojo. No hay PR abierta que lo
  toque. Es un workflow (fuera de esta tarea). Fila: `.ci/pendientes/actions/2026-12-24-contratos-en-main-rojo-run-51536384809-2.md`.
- Los arreglos están en commit local en la rama `fix/sitewide-tres-rojos` (worktree `.worktrees/sitewide-3rojos`),
  sin empujar. Cuando main vuelva a verde: rebase, push, `gh pr create` + `gh pr merge --auto --squash`.

## Pendiente
- Push y PR de esta rama (ver arriba).
- Run de `sitewide-reflow-qa.yml` en main tras fusionar (lo despacha y mira el jefe; norma: el trabajador no espera CI).
- Si sale verde: borrar `.ci/pendientes/actions/2026-12-24-rojos-en-main-sin-parar-3-dias-sitewide.md` en otra PR.

## Notas
- Git muy lento (varios trabajadores): el worktree se dejó en sparse con solo los ficheros tocados, `qa/`, `scripts/`,
  `tests/` y `.ci/`.
