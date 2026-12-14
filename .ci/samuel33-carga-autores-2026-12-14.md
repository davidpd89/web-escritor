# samuel33 · carga nocturna y autores (2026-12-14)

## Hecho
- **PR**: esta (solo `scripts/resumen_carga.py` + `tests/test_resumen_carga.py` + este informe). La PR anterior #2271 la cerró otro trabajador por solapar con #2269 (reparadores en origen: título único, precio 0,99 €, dos puntos); no la reabro. Lo mío que #2269 no trae: el resumen.
- `python scripts/resumen_carga.py [--run ID] [--local] [--autores]`: 10 líneas con libros nuevos, cuarentena (de la carga y acumulada) por motivo, reparados en origen, PR de datos y estado, y si el fallo fue de datos o de código. Lista con `gh_listas.ultimas` (contrato de listas de `gh`).
- **Carga**: el run 49306223561 (3 h 34) transformó 994 libros y pasaron las comprobaciones de datos (225 + 1165 contratos), pero no publicó: `ReglaRota: Cambios fuera de los artefactos permitidos: ['data/reading-reglas-por-reparar.json']`. Fallo de **código** (el registro de reglas de #2263 no estaba en las rutas publicables). Lo arregla #2273 (otro trabajador, auto-merge, aún abierta al cerrar este informe). Runs 49287482587 (sin libros nuevos, fallo) y los programados 49303786062 / 49334186564 (verdes, 0 nuevos). La PR de datos #2253 sigue abierta y DIRTY.
- **Orden de carga** verificado en código: `autores_de_novedades` → `semillas_autores` (primero), `priorizar` por escalones, autores nuevos desde altas de Amazon con Creators API (`n-<clave>`), sin Open Library; el test de `test_resumen_carga.py` vigila que no entre.
- **Autores**: foto (`enrich-author-photos.py`) y Wikidata ya corren dentro de `refresh-reading-catalogue.py` con plazo; no hizo falta tocar nada. Cifras (`--autores`): 3780 fichas · 505 con foto libre (13 %) · 3780 con descripción · 965 con texto propio (26 %); 510 autores pendientes de probar foto.

## Comprobado
`pytest tests/test_resumen_carga.py tests/test_gh_listas.py` (16 pasadas) y `unittest tests.test_lecciones` OK. Resumen probado contra los runs 49306223561, 49287482587 y 49334186564. CI de esta PR: pendiente al escribir (ver PR).

## Fallos y su control
- CI roja de #2271: (a) `resumen_carga.py` listaba con `-L` (control: `tests/test_gh_listas.py`); (b) mi test nuevo de títulos no estaba en `CODIGO` de `test_check_reading_data_cobertura.py`; (c) `test_reading_formats` roto en main por #2255 + #2250 (la tarjeta compacta ya no lleva casillas sin precio); main ya lo corrigió. Controles ya existentes en cada caso; no añado lección nueva.
- Mi worktree y rama local desaparecieron al cerrarse #2271; recuperé el trabajo desde `origin/fix/carga-autores-samuel33`.

## Pendiente
- Punto 2 (`nodos_sin_mapear` → `AMAZON_SUBJECTS`): los artefactos `reading-intake-review` no caducados de los últimos 25 runs no traen `carga-*-transformar.json` ni nodos; no se inventan. Hacerlo cuando un run los traiga.
- Tras fusionar #2273: relanzar `reading-catalogue-sync` y `python scripts/resumen_carga.py`; cerrar #2253 si queda obsoleta.
- 2815 autores sin texto propio (se generan con `reading-author-texts.py`, fuera de la carga: no usa LLM).

## Prompt para seguir
«Lee .ci/samuel33-carga-autores-2026-12-14.md. Si #2273 está fusionada, lanza reading-catalogue-sync y ejecuta python scripts/resumen_carga.py; si trae carga-*-transformar.json, mapea sus nodos_sin_mapear en AMAZON_SUBJECTS con test. Una tarea, PR con auto-merge.»
