# Filtros de la maqueta 4 + cascada (p97) — 23/12/2026

Tarea del jefe (23/12): diseño aprobado por David el 23/12 (maqueta 4, https://claude.ai/artifact/PwU8GNvMb1Gi4h7pjQEfwR,
y cascada como en Pasajes). Filas de `.ci/PENDIENTES.md`: «Filtros nuevos (maqueta 4…)» y «Filtros paso a paso».
Rama `filtros-maqueta4-2312` (worktree `.worktrees/filtros-maqueta4`).

## Qué había ya en main (no se rehízo)
- #2686/#2701/#2717/#2728: cascada grupo → género → subgénero con contadores recalculados, nivel Subgénero en el
  panel, «Edición de bolsillo» en Formato y el género antiguo de la IA fuera de escena (`data-facet-offstage hidden`,
  sin «Filtrar por género») cuando hay rutas de Amazon.
- Faltaba: arriba salían **10** botones (Novela, Poesía, Teatro, …) en vez de los **8 grupos fijos**, y la cascada
  ordenaba los hijos por recuento en vez de alfabéticamente («géneros alfabéticos en todos los niveles»).

## Cambios
- `config/generos-jerarquia.json`: `fila_arriba` con los 8 grupos en su orden (Novela, Cómic y manga, Infantil y
  juvenil, Historia y ensayo, Salud y crecimiento, Cocina, Ocio y viajes, Estudio y trabajo). Novela = tipos
  novela + poesía + teatro; el resto, un tipo cada uno. El árbol D6 (ADR 0012) no cambia: Poesía y Teatro siguen
  siendo tipos, no géneros de Novela.
- `scripts/build-reading-catalogue.py`: `top_row_groups` + `route_chips` pintan un botón por grupo; el botón marca el
  primer tipo con libros y lleva los demás en `data-route-siblings`. Un tipo sin grupo en la configuración saldría
  como botón propio al final (ningún libro sin botón).
- `assets/reading-catalogue.js` (cascada): con Novela elegida, Poesía y Teatro salen como hijos detrás de los 12
  géneros (fuera del límite de «Ver todos»); al elegir uno el camino es «Novela › Poesía › …». Hijos en orden
  alfabético (las edades de Infantil conservan su orden fijo). Un botón de grupo solo se desactiva si todos sus
  tipos se quedan sin libros. Sin CSS nuevo: mismas clases y estilos.
- `qa/reading-catalogue-browser.mjs`: comprueba los 8 grupos y su orden, el orden alfabético y el camino
  Novela › Poesía (sustituye la aserción «de más a menos libros»).
- `tests/test_filtros_fila_arriba.py` (nuevo): contrato de `fila_arriba` (8 grupos aprobados, cada tipo en un solo
  grupo), de `route_chips` con rutas sintéticas y del JS de la cascada (atributos, hermanos tras «Ver todos», sin
  orden por recuento).

## Comprobado
- `pytest tests/test_filtros_fila_arriba.py tests/test_generos_jerarquia.py tests/test_reading_panel_facetas.py
  tests/test_catalogue_panel_js.py`: 24 passed. `node --check` del JS y de la QA.
- Puerta rápida (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 54 passed.
- Dirigidos del catálogo (buscador sin JS, foco/rango, recuentos, versiones, route_ages, navegación UX, salida de
  rutas): 29 passed, 4 fallan solo por no existir `recomendaciones/index.html` en el worktree parcial (se materializa
  en CI).
- `puerta_previa.py`: 321 contratos (> 50) → la cubre Actions.
- QA de navegador local (Playwright, render real de las 543 páginas del catálogo con 26.039 libros y
  /recomendaciones/generos/fantasia/, sin `load_texts`), escritorio 1366×900 y móvil 390×844: 40/40 OK —
  8 grupos en orden; género IA oculto y sin «Filtrar por género»; «Edición de bolsillo» en Formato; Novela abre sus
  12 géneros en orden alfabético + Poesía (1.051) y Teatro (203); recuento 24.144 → 5.524 libros al elegir Novela;
  género → subgénero (camino de 3); Novela › Poesía con 7 géneros debajo (`#grande=poesia`); sin errores de JS.
- Capturas: `.ci/filtros-maqueta4-capturas/` (escritorio y móvil: fila, grupo elegido, Novela › Poesía).

## Fallos / incidencias
- El puerto 4391 lo usa el proxy de QA de otro trabajador (`qa-catalogo-rojo`); la primera QA salió contra su web.
  Se repitió en el 4817 con servidor propio, ya cerrado.

## Pendiente
- CI de la PR (auto-merge squash) y QA tras despliegue en producción.
- Si David quiere Poesía/Teatro mezclados en orden alfabético con los géneros de Novela (hoy van detrás), es un
  cambio de una línea en `renderCascade`.

## Procesos
- Cerrados: servidor http.server propio (4817). No se abrió ningún Edge. No queda nada mío en marcha.
