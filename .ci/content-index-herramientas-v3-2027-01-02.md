# Check content indexes rojo en main: herramientas-index.css ?v=2 en dos guías (02/01/2027)

## Fallo
- Workflow `content-index-check.yml`, runs rojos 53220744732 (3200f1b44) y 53224013709 (2719c74fd).
- Paso caído: `python scripts/check-asset-versions.py` → 2 issues en 83 960 páginas:
  - `recursos/conciertos-musica-de-cine-madrid/index.html: herramientas-index.css?v=2 (expected ?v=3)`
  - `recursos/traductor-autonomo-clientes-directos/index.html: herramientas-index.css?v=2 (expected ?v=3)`

## Causa
Carrera entre dos PR fusionadas casi a la vez:
- #3675 (3200f1b44) subió `herramientas-index.css` a `v=3` (check-asset-versions.py, build-tools-hub.py y páginas existentes).
- #3677 (1461db7d2) añadió las dos guías nuevas copiando la cabecera con `v=2`.

## Cambio
- Las dos guías pasan a `herramientas-index.css?v=3` (origen: son HTML escritos a mano, sin generador).
- Fila nueva en `.ci/pendientes/actions/2027-01-02-check-content-indexes-rojo-runs-53220744.md`.

## Verificado
- No queda ningún `herramientas-index.css?v=2` en el árbol (git grep, rc=1).
- Tests previos al push: 62 passed.

## No verificado / pendiente
- `check-asset-versions.py` completo no corre en local (pide materializar el catálogo, 4 GB): lo cubre Actions.
- `puerta_previa.py` superó 300 s sin salida: la cubre Actions.
- Veredicto del run despachado en la rama: lo sigue el jefe.
- Arreglo permanente: que las guías nuevas tomen la versión vigente de la hoja (plantilla o comprobación en la PR).

## Aviso: main-contratos rojo ajeno
- Último «Contratos en main tras fusionar» completado (run 53211557866) en failure; en la cabeza de main siguen rojos en local `tests/test_libros_escribir.py::test_generador_al_dia` (build-libros-escribir.py --check = 1) y `tests/test_navigation_territories.py` (2 fallos). No tienen que ver con este cambio; se empuja igual porque la tarea pide la PR. Los checks de la PR pueden caer por eso hasta que main se arregle.
