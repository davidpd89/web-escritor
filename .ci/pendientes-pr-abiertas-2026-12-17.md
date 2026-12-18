# Pendientes: PR abiertas tras #2427 (17-18/12/2026)

PR abiertas que tocaban `.ci/PENDIENTES.md`: #2383, #2375, #2370 (las demás de la lista ya no lo tocan). Ninguna es rama del bot.

| PR | Filas convertidas | Estado |
|---|---|---|
| #2370 | 4 filas `jefe12 16/12` -> `.ci/pendientes/revisar-17-12/2026-12-18-jefe12-*.md` (no existían por la migración). Además fusion-023 marcada [x] descartada (#2439 cerrada) | Merge de origin/main hecho, `--comprobar` válido, empujado |
| #2375 | 1 fila (orden de claves, [x]) NO convertida | Merge abortado: choca ADEMÁS en `data/reading-catalogue/libro-categorias.json` y `scripts/editoriales_desde_libros.py` |
| #2383 | 1 fila (buscador, [x]) NO convertida | Merge abortado: choca ADEMÁS en `qa/reading-catalogue-browser.mjs`, `scripts/check-asset-versions.py`, `scripts/templates/reading-catalogue.html.tmpl` |

Clase nueva: PR DIRTY que choca con main en código/datos además de PENDIENTES.md (#2375, #2383); requiere resolver a mano por su autor.
Fila a convertir cuando se resuelvan: #2375 (orden claves libro-categorias, hecha, `.ci/orden-claves-categorias-2026-12-16.md`); #2383 (buscador indice-catalogo, hecha, `.ci/b6-buscador-dom-2026-12-16.md`).
Nota: `wt.py ligero` falla en este equipo (NotADirectoryError); usé `git worktree add`.
Puerta previa local: superó 10 min; la cubre Actions.
