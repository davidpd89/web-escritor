# Auditoría de Amazon: por qué no publicaba desde el 22/12 (24/12/2026)

## Causa (comprobada)
- Publica la tarea de Windows `web-escritor-amazon` (scripts/install-amazon-edge-task.ps1): `reading-amazon-audit.py run`
  lanza `publish` a las 18 h. No hay workflow de Actions que la publique.
- Desde el 22/12 el lanzador enlaza `.local/reading-amazon-audit` (junction) a `%LOCALAPPDATA%\amazon-fichas-estado`.
  El árbol limpio de publicación era `LOCAL/main`, su ruta real quedaba fuera del repo y `reading_catalogue_store._load`
  lo rechazaba: `ValueError: Catálogo fuera del repo y de las carpetas temporales` (publish.log, 23/12 18:21 y 18:39).
- El registro local sí trae los campos: 1414 fichas (23-24/12); peso_g 609, mas_vendidos 559, otros_papeles 95,
  tambien_vieron 53, traductores 38, ilustradores 26, tambien_compraron 3.

## Cambios
- `scripts/reading-amazon-audit.py`: árbol de publicación en `.local/reading-amazon-audit-main` (fuera del junction).
- `tests/test_amazon_audit_arbol_publicacion.py`: el árbol no cae en ninguna carpeta que enlaza el lanzador y el
  almacén del catálogo lo acepta.
- Fila `.ci/pendientes/formatos-precios/2026-12-21-aplicar-al-catalogo-los-campos-de-ficha.md`: línea con el dato medido.

## Verificaciones
- Test nuevo + tests rápidos de la norma: 58 passed.
- `puerta_previa.py`: pasó de 10 min en local, cortada; la cubre Actions.

## Publicación real (intentada, no completada)
- Lancé `publish()` desde el worktree con el registro real (mismos junctions que el lanzador y sin esperar CI).
  A los 20 min el límite de la sesión cortó el proceso, con solo 2 portadas escritas y sin PR (lo más probable es que
  esperase el candado del catálogo, que permite una sola carga por equipo). No lo relancé. Árbol temporal y enlaces borrados.

## Pendiente
- La tarea coge el arreglo en su siguiente arranque desde origin/main y publica a las 18 h. Cuando fusione esa PR de
  auditoría, medir los campos en data/ de main y borrar la fila.
