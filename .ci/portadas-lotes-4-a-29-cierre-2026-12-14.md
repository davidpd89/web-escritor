# Informe: regeneración de portadas provisionales, lotes 4 a 29 (14/12/2026)

## Hecho
- Lotes 4 a 28 de 75 (el 28 con las últimas ~33) aplicados al almacén `web-escritor-portadas-2` y fusionados, una PR por lote con auto-merge (#2172 … #2244). Cada lote verificado 75/75 (200 + SHA-256 en Pages) antes de abrir PR; 0 comprobaciones obligatorias en rojo.
- `regenerar_portadas_provisionales.py --contar` en el main actual: **candidatos: 0**. Regeneración completa.
- Lote 29 (#2245): se abrió por el bucle con 0 libros; solo añade `.ci/portadas-lote-29.json` con `[]`. Inofensivo (fichero vacío de checkpoint).

## Incidencias resueltas (sin tocar workflows)
- Pages del almacén: el build tras el lote 27 quedó `errored` y dejó 75 URL en 404. Se relanzó con `POST /pages/builds` (API de Pages del propio almacén); tardó ~25 min en `built`; luego 75/75 y PR #2243.
- Pages tarda en publicar: 13-27 URL fallaron en el primer intento de varios lotes; se reintenta con espera.
- Worktree `wt-portadas-lote1` desapareció dos veces (borrado externo); se trabajó en `C:\GIT\wt-claude-portadas-9301`.
- `git fetch` "cannot lock ref", `pull` "multiple branches" e `index.lock`: reintentos en el script.
- El sondeo de `gh` desde una carpeta sin repo giraba sin fin; ahora usa `-R`.

## No comprobado / pendiente
- `build-reading-catalogue.py --check` local no se ejecutó (>10 min); lo cubre la CI de cada PR.
- Muestra visual antes/después no repetida por lote (solo el procedimiento original).
- Quedan en el almacén los objetos antiguos (URLs inmutables, por diseño).

## Procesos
Sin navegador ni procesos propios activos. `C:\GIT\_almacen_tmp` y el worktree propio se retiran al cerrar (ver pie del chat).

## Prompt para seguir
"Lee .ci/portadas-lotes-4-a-29-cierre-2026-12-14.md; la regeneración de portadas está completa (0 candidatas). Siguiente tarea: la que indique David."
