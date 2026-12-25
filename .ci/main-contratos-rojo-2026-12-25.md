# main-contratos rojo 25/12 — cierre (2026-12-25)

## Problema
- `main-contratos.yml` rojo en main: run 51701854465 (95ba84427, 01:28 UTC) https://github.com/davidpd89/web-escritor/actions/runs/51701854465
- Último verde anterior: run 51650629784 (c006a1594, 24/12 19:12 UTC).
- Tests caídos: `tests/test_public_time_semantics_codex_p2.py` (3, reloj de Madrid tras #2997),
  contrato de columnas de la hoja (`['categorias_amazon'] != []`, campo nuevo de #3013) y texto del aviso de afiliación (#2996 rel=sponsored).

## Cambios
- PR #3020 (fusionada 02:13 UTC): https://github.com/davidpd89/web-escritor/pull/3020
  reloj de Madrid en los tests que parchean `TODAY` (sustituyen la línea entera), `categorias_amazon` declarada en la hoja y aviso de afiliación sin jerga.
- Esta PR: solo este informe y la fila `.ci/pendientes/actions/2026-12-25-main-contratos-rojo-25-12-run-5170185446.md` (abierta).

## Verificaciones
- `main-contratos.yml` despachado sobre `fix/main-contratos-1225`: run 51707566191 **success** (3 jobs verdes)
  https://github.com/davidpd89/web-escritor/actions/runs/51707566191

## Incidencias
- Dos ejecuciones anteriores del trabajador se quedaron paradas sin responder (vigilante 03:21 y 03:33), probablemente esperando ese run (shard 1/2 tarda unos 22 min). Esta sesión retomó el worktree `.worktrees/contratos-1225` y no hubo que tocar el código.
- No había locks de git rancios (solo los del demonio tgrep, que no se tocan).

## Pendiente
- Ver en verde el siguiente run de `main-contratos.yml` en main después de #3020 y entonces marcar la fila con `[x]`.
- Causa de fondo (fila abierta): las PR que cambian una línea o un texto que vigila un contrato se fusionan sin pasar ese contrato.
