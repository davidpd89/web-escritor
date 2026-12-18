# Pendientes conciliados (16/12/2026)

Tarea del jefe: contrastar cada línea `- [ ]` de `.ci/PENDIENTES.md` con GitHub (`gh pr view`) y con main.

## Cambios
- 14 líneas marcadas `[x]` con evidencia: #2302 (3 líneas de filtros), #2296, #2297/#2298/#2303, #2304, #2299/#2305/#2306, #2277/#2280, #2314, #2316, #2285 cerrada, informes de samuel50 y samuel52 en main.
- 2 líneas `[x] OBSOLETA`: #2313 (cerrada sin fusionar; informe y script llegaron por #2320) y el aviso horario de las 20:45 del 15/12.
- No se ha borrado ninguna línea. No se han tocado #2345 ni #2331.

## Comprobado
- Estado de las 23 PR citadas en líneas abiertas con `gh pr view` (21 fusionadas, #2285 y #2313 cerradas).
- Lista de PR posteriores a #2306 con `gh pr list` para localizar los arreglos en vuelo.
- Existencia de informes y de `scripts/medir-actions.py` en origin/main.

## No comprobado
- Las verificaciones de la carga 15→16/12 (líneas 7, 74, 81): #2330 se cerró y #2345 sigue abierta, así que falta saber si el lote 2 despachó sin 422 y si el lote 3 publicó sin fotos de autor huérfanas.
- No se ha lanzado ni sondeado CI.

## Siguen abiertas
Ejecutables sin David:
1. Línea 7/74/81: cuando se fusione la PR de datos de la carga 16→17/12, comprobar en su run que no hay 422 de despacho ni referencias de fotos sin fichero, y marcar las tres líneas.
2. Línea 76: revisar si la cuarentena de `isbn-9788470749919`, `isbn-9788413197845` e `isbn-9781329655430` se ha vaciado; #2386 (abierta) cubre el título vacío.
3. Línea 125: ejecutar `python scripts/formatos_perdidos.py` tras la próxima carga y anotar cuántos de los 681 libros ganan segunda tapa.
4. Línea 83 (#2375), 85 (#2380), 95 (#2374), 98 (#2383), 102/105 (#2390), 114 (#2379), 115 (#2387), 90 (#2381) y 67 (#2384): cada una tiene su PR abierta; vigilar y marcar al fusionarse.
5. Línea 69: leer `~/.codex/sessions` por `rate_limits` y anotar si Codex ya tiene cuota (la tarea móvil pasó a samuel53, #2381).

Esperan al 18/12 (no ejecutables aún): líneas 68, 89, 101, 108, 119 (ADR 0008/0009; #2350 y #2366 abiertas).
Necesitan a David: líneas 79 y 126.

## Continuar en un chat nuevo
«Lee .ci/pendientes-conciliados-2026-12-16.md y cierra las líneas 7/74/81 de .ci/PENDIENTES.md contra la PR de datos de la carga 16→17/12.»
