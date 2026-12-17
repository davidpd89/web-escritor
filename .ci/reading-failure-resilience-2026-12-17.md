# reading-failure-resilience: 37 rojos en main (17/12/2026)

## Causa (comprobada con el log del run 49960968381 y su artefacto results.json)
- Workflow «Catalogue failure resilience (advisory)» (id 392754656). Primer rojo en main: run del 12/12 04:09 UTC, commit
  c9ed130c5 (#2134, panel lateral plegable). Último verde: b42861831. Desde ahí rojo continuo (el resto, cancelados por concurrencia). No es requerido, por eso nadie lo veía.
- Dos fallos, dos clases:
  1. **Test sin actualizar** (10 de 12 casos): `precio_max` quedó dentro de `<details data-panel-section="precio">` plegado;
     `locator.fill` esperaba 8 s con «element is not visible». #2134 actualizó otros QA (`catalogue-date-input.mjs`, etc.) y este no.
  2. **Código roto** (caso `script-unavailable`): #2134 sacó el buscador del `<fieldset disabled>` (`.catalogue-search-area`),
     así que sin JS quedaba activo y aparentaba buscar. El test tenía razón.

## Cambios
- `scripts/build-reading-catalogue.py` (`filter_panel`): el buscador nace `disabled`.
- `assets/reading-catalogue.js` (`enableControls`): habilita/deshabilita el buscador junto al resto (también en el camino de error).
- `qa/reading-failure-resilience-browser.mjs` (`openFilters`): abre las secciones `details[data-panel-section]`.
- `tests/test_catalogo_buscador_sin_js.py`: test por clase (todo `data-filter` fuera del fieldset nace deshabilitado y el JS lo habilita). Falla sin el arreglo (comprobado).
- `config/lecciones/buscador-fuera-del-fieldset.json` (estado automática) y fila en `.ci/PENDIENTES.md`, sección «ACTIONS: registro problema → solución permanente» (la sección no existía en origin/main; se crea).
- Workflow sin tocar: la prueba sigue vigente (no está obsoleta), ADR 0009 no aplica.

## Verificaciones
- Local: `pytest` de los tres de ANTES DE CADA PUSH + `test_lecciones.py` + test nuevo: 48 passed.
- NO comprobado en navegador local: materializar el catálogo (build-reading-catalogue.py) superó los 10 min en esta máquina. La QA
  de navegador solo corre en push a main (no es requerida en PR): el veredicto real es el run de «Catalogue failure resilience» tras la fusión.

## Pendiente
- Tras fusionar: confirmar que el run de main de ese workflow sale en verde y marcar [x] la fila de PENDIENTES.
- Si sigue rojo por otra cosa (p. ej. el `fill` de fechas/páginas o el chip del panel móvil), será tarea nueva con el log del run.
- Idea no hecha (fuera de alcance): que el reparto/jefe avise de workflows no requeridos con >N rojos seguidos en main.
- La skill pide `config/lecciones.json`; hoy las lecciones son un fichero por lección en `config/lecciones/` (#2394), se usó eso.
