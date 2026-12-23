# Visual regression rojo en main: baselines tras «un solo azul» (23/12/2026)

Rama `agent/baselines-azul-titulos`, worktree `.worktrees/baselines-azul` desde origin/main `27c07f84d`.

## Diagnóstico

- Último verde: `047099c5e` (run 51349583874). Primer rojo: `2a6d2a691` (run 51349944083). Último rojo: `27c07f84d`
  (run 51351734713).
- Entre ambos hay un único commit: #2774 «Un solo azul, un solo estilo de título y Telegram en círculo» (diseño
  aprobado por David el 23/12). Cambia el h1/h2/h3 y el azul en todas las páginas v1 → cambian la altura de la página
  y los píxeles.
- Log del último rojo: 21 de 24 capturas con `diff=100% (dimensiones distintas)` (12 FAIL duros + 9 soft); solo
  `recomendaciones__*` da 0 %. No es un fallo del código: es el cambio visual previsto, y las baselines no se
  recapturaron (el informe de #2774 lo dejaba pendiente: «falta descargar el artefacto `visual-baselines` y
  commitearlo»).

## Arreglo en origen

- Captura en CI (ubuntu-24.04, nunca local): `visual-regression-qa.yml` con `capture_baseline=true` sobre main
  `27c07f84d`, run 51361039716 (verde): https://github.com/davidpd89/web-escritor/actions/runs/51361039716
- Artefacto `visual-baselines` (24 PNG) copiado a `qa/visual-baselines/`: cambian 21; las 3 de recomendaciones son
  idénticas (coincide con el 0 % del log). Revisada a ojo `asistente__mobile.png`: h1 Manrope azul único, pie normal.
- Sin tocar el workflow, el umbral ni el script de comparación.
- Fila de seguimiento: `.ci/pendientes/actions/2026-12-23-visual-regression-rojo-en-main-2-runs-51.md`.

## Verificación

- Comparación despachada sobre la rama (`gh workflow run visual-regression-qa.yml --ref agent/baselines-azul-titulos`):
  ver PR y salida del trabajador para el run y su veredicto.

## Pendiente

- Arreglo permanente del método: que una PR con CSS transversal recapture y commitee baselines en la misma PR (o que
  el plan de CI lo avise), para no dejar main rojo tras fusionar. Anotado en la fila de pendientes.
- Incidencia local: `wt.py nuevo` se cortó a los 10 min (git lento con varios trabajadores) y dejó el índice vacío;
  se recuperó con `git reset -q` y `git checkout -- <rutas>`.
