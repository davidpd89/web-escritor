# main-contratos rojo: el publicador no admitía /recomendaciones/entrevistas/ (30/12/2026)

## Problema
- Run rojo: https://github.com/davidpd89/web-escritor/actions/runs/52805766726 (d4fdcd998, schedule 17:46 UTC).
- Último verde: run 52770170390 (e9bdc79da, 14:28 UTC).
- Job `todos 1/2`: `tests/test-reading-publication.py` → «El publicador rechazaría salidas del builder:
  recomendaciones/entrevistas/ejemplo/index.html, recomendaciones/entrevistas/index.html».
- Causa: #3515 (8b33b13) y #3526 (03eb06d) hacen que build-reading-catalogue.py escriba la sección Entrevistas, pero
  `allowed_path` de `scripts/publish-reading-refresh.py` no la tenía en su lista de secciones.
- Job `todos 2/2`: exit 143, «The runner has received a shutdown signal» (el runner se apagó, no falló ningún contrato).
  No lo provocó código del repo; queda comprobarlo con el dispatch en la rama.

## Arreglo
- `entrevistas` añadida a las secciones de `allowed_path` (índice y ficha `/recomendaciones/entrevistas/<slug>/`).
- `tests/test-reading-publication.py`: las dos rutas pasan a la lista explícita de rutas admitidas.
- La PR #3535 (rediseño de entrevistas, sin auto-merge) trae el mismo cambio en esa línea: el texto queda idéntico,
  así que git no da conflicto.

## Verificaciones
- Local: `allowed_path` acepta las dos rutas y rechaza `..` y la profundidad 2; los 4 tests rápidos previos al push: 62 pasan.
- `puerta_previa.py`: pasó de 600 s en local, la paré; la cubre Actions.
- Dispatch de main-contratos.yml en la rama `fix/entrevistas-publicador`: ver la salida del worker (PR y run).

## Pendiente
- Verde del dispatch en la rama, y el siguiente run de main tras fusionar.
