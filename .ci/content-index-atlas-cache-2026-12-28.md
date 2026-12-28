# Check content indexes rojo en main: Atlas fuera de la caché de generados (28/12/2026)

## Síntoma
- Runs rojos: 52317074667 (cd9dbbfac) y 52325056899 (98a75c575).
- Grupo `paginas`: `[broken] atlas-literario/paris/index.html -> /recomendaciones/libros/europa-2031-la-caida-final-9798237740882/`.
- Grupo `catalogo`: `pagefind/ is stale` en `atlas-literario/index.html` y `atlas-literario/paris/index.html`.

## Causa
- El libro es `autopublicado: true` → `portada_provisional.en_la_web` lo excluye → no tiene ficha.
- `atlas-literario/paris/index.html` versionado en 98a75c575 aún lo enlazaba. `build-atlas-pages.py` (en la
  cadena de `materializar_generados.py` desde el 27/12) lo quita al regenerar, pero escribe en la raíz sin
  `--out` y la acción `.github/actions/materializar` no guardaba `atlas-literario/` en la caché `generados-v4`.
- Con acierto de caché: Atlas del commit (con el enlace) + pagefind construido con el Atlas regenerado →
  ambos errores. No lo rompió #3369 (cd9dbbfac): fue el primer run tras una caché así; #3357 (3a7924d)
  volvió a versionar París sin el enlace, pero la clase de fallo seguía abierta para la próxima carga.

## Cambio (PR en la rama `fix/atlas-paris-enlace-roto`)
- `.github/actions/materializar/action.yml`: `atlas-literario` y `data/atlas-routes-manifest.json` en las
  tres listas (restore, restore2, save). Cambiar las rutas cambia la versión de la caché: no hay acierto viejo.
- `tests/test_materializar_generados.py`: `SALIDAS_SIN_FLAG` + contrato de que esas salidas van en la caché y
  de que `build-atlas-pages.py` no escribe otras carpetas sin declararlas.
- `.github/workflows/content-index-check.yml`: el `workflow_dispatch` en una rama compartía el grupo de
  concurrencia `…-main` y el siguiente push a main lo cancelaba en cola (run 52341267533). Las ramas que no son
  main van ahora en su propio grupo (`github.ref`); main y la noche siguen igual (ADR 0009,
  `tests/test_ci_arquitectura.py` en verde).
- Fila: `.ci/pendientes/actions/2026-12-28-cache-de-generados-sin-atlas-literario-c.md`.

## Verificado en local
- `build-atlas-pages.py` sobre 3a7924d: sin diferencias con lo versionado (París ya sin el enlace).
- `tests/test_materializar_generados.py` 29/29; puerta rápida (4 ficheros) 62 ok; `puerta_previa.py` en verde.

## Pendiente
- Ver en verde `content-index-check.yml` despachado en la rama (enlace en la salida del trabajador / PR).
- Limitación conocida: al restaurar la caché no se borran páginas de ciudad que el builder haya retirado y
  sigan en git (tar no borra); hoy no hay ninguna (el builder local no da diferencias).
