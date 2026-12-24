# Conciliar pendientes jefe/arrastrado — 24/12/2026

Secciones: `jefe-16-12`, `jefe-15-12`, `arrastrado`, `catalogo-movil-14-12`, `redirecciones-404` (origin/main).
Resultado: 19 filas cerradas (ficheros borrados, también los `_seccion.md` de las cinco secciones, que quedan vacías).
`python scripts/pendientes_indice.py --comprobar`: 58 entradas en 8 secciones, válidas. No se tocaron formatos-precios ni actions.

| Fila | Estado | Prueba (comprobada el 24/12) |
|---|---|---|
| jefe-16-12/001 RRSS #251 Pinterest | cerrada | rrss-davidporto-CODE #251 MERGED 2026-12-16T09:10Z |
| jefe-16-12/002 cola.ps1 | cerrada | Informativa, hecho 16/12 fuera del repo; nada que seguir en el repo |
| jefe-16-12/003 RAM VS Code | cerrada | Nota de RAM de un día; no es tarea del repo |
| jefe-16-12/004 21 PR y controlador ADR 0008 F1 | cerrada | #2350 MERGED 2026-12-17 |
| jefe-16-12/005 jefe05 espera #2340/#2328 | cerrada | #2340 MERGED 17/12, #2328 MERGED 16/12 |
| jefe-16-12/006 borrar worktrees tras controlador | cerrada | Limpieza local (wt.py/worktrees.py); los worktrees citados ya no existen |
| jefe-16-12/007 ADR 0009 ruleset/transición | cerrada | `config/checks-requeridos.json`: `transicion` vacía (contextos y workflows []) |
| jefe-16-12/008 strict en el ruleset | cerrada | Decidido no activarlo (#2762 MERGED 23/12); `gh api` rulesets: strict=false, 2 checks |
| jefe-15-12/001 #2286 | cerrada | #2286 MERGED 2026-12-15T06:44Z |
| jefe-15-12/002 cuarentena lote 1 | cerrada | #2269 MERGED 15/12; la fila ya era [x] y no pedía más |
| jefe-15-12/003 Samuel43 filtros numéricos | cerrada | #2288 MERGED 15/12 |
| jefe-15-12/004 carga 15→16/12 | cerrada | #2284 y #2286 MERGED; #2285, #2330 y #2345 CLOSED (sustituidas por cargas posteriores) |
| arrastrado/001 Samuel24 | cerrada | `.ci/samuel24-final-2026-12-14.md` en main; #2241 MERGED, #2247 CLOSED |
| arrastrado/002 limpieza de worktrees y Edge 9239 | cerrada | Ninguno de esos worktrees en `git worktree list` ni en `.worktrees/` |
| arrastrado/003 cuotas Codex/cuentas | cerrada | Foto de cuotas a 16/12, ya pasada; sin acción |
| catalogo-movil-14-12/001 #2250 | cerrada | #2250 MERGED 2026-12-14 |
| catalogo-movil-14-12/002 falta etiquetas/test móvil/Kindle | cerrada (duplicada) | Etiquetas → `catalogo-movil-david/004` (abierta, espera a David, comprobada en producción 390x844 el 24/12); huecos Kindle/Audible → `formatos-kindle-audible/001`. Ya estaba todo en esas filas, así que no hubo que fusionar nada |
| redirecciones-404/001 A) mayúsculas → 404 | cerrada | `/Recomendaciones/` en producción carga `404-redirect.js`; `uppercase_path` en `scripts/check-internal-graph.py`; #2352 y #2371 MERGED |
| redirecciones-404/002 B) bot-books.json | cerrada | `curl https://davidportodiaz.com/recomendaciones/bot-books.json` → 200; #2371 MERGED |

## Lista de David
- Elegir el formato de las etiquetas de género (fila `catalogo-movil-david/004`, sigue abierta; no es de este lote).

## Fallos encontrados
- Ninguno real abierto en este lote, así que no hay PR de arreglo aparte.

## Pendiente
- Fusión de esta PR (auto-merge; el seguimiento lo hace el jefe).
