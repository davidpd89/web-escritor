# Índice de búsqueda del catálogo más ligero (23/12/2026)

Rama `perf/indice-busqueda-ligero`. Fichero: `recomendaciones/indice-catalogo.json` (lo pide `assets/reading-catalogue.js`
en la primera búsqueda o filtro; no se pide en la carga en frío).

## Por qué pesaba
Formato 1: una fila de 17 textos por libro. Producción 23/12: 28.156 libros. Por columna (bruto): título 1,70 MB,
categorías 0,92 MB, autor 0,71 MB, format-prices 0,57 MB, book-id 0,56 MB (casi siempre «isbn-» + ISBN, repetido),
editorial 0,51 MB, formatos 0,41 MB, etc. Muchas columnas tienen pocos valores distintos (grupo 15, formatos 12,
género 12, categorías 1.111, editorial 3.506) y se repetían como texto en cada fila; `year` siempre vacío.

## Cambio (sin perder datos ni cambiar lo que se ve)
Formato 2 (`encode_catalogue_index` en `scripts/build-reading-catalogue.py`): por columnas, diccionario (más frecuente
primero + índices enteros) en cada columna donde ahorra, y `book-id` = 0 cuando es «isbn-» + ISBN. El JS (`decodeIndex`)
lo deshace a las mismas filas de texto del formato 1 antes de validar: el resto del script no cambia. El JS acepta v1 y v2;
un JS viejo en caché con un índice v2 lo rechaza y cae a la ruta de páginas (que ya existía).

## Cifras (índice real de producción, 28.156 libros)
| | bruto | gzip -9 | brotli 11 (lo que se sirve) | B/libro bruto | B/libro gzip |
|---|---|---|---|---|---|
| antes (v1) | 7.824.910 | 2.084.390 | 1.352.905 | 277,9 | 74,0 |
| después (v2) | 4.361.533 | 1.447.529 | 1.121.887 | 154,9 | 51,4 |
| ahorro | −44 % | −31 % | −17 % | | |

(El «1,8 MB» del backlog era de 16/12 con 26.125 libros; ya eran 7,8 MB brutos con 28.156.)

## Contrato (tests/test_catalogue_index.py)
- Tope que escala: `len ≤ 4000 + 200 B × libros` (real: 155 B/libro) y v2 menor que v1.
- Ida y vuelta v2 → filas idénticas (incluye book-id propio e ISBN vacío).
- El JS real (`decodeIndex`, `normalize`, `searchQuery`, `searchOf` extraídos de `assets/reading-catalogue.js`, con node)
  decodifica igual que Python y una búsqueda sintética encuentra cada libro por título, autor e «ISBN …».

## Verificado
- Sobre el índice real: decodificado JS == filas v1 (28.156) y 60/60 búsquedas (20 libros × título/autor/ISBN).
- `pytest tests/test_catalogue_index.py`: 8 passed en local (19 min, carga el catálogo entero). Tests previos al push (4 ficheros): 54 passed. `node --check` del JS: OK.
- No ejecutado en local: `puerta_previa.py` (la cubre Actions) ni eslint (sin node_modules en el worktree).

## Pendiente
- Medir en producción tras desplegar (`scripts/medir-buscador-indice.mjs`): bytes transferidos del índice y tiempo de la
  primera búsqueda. El cuello de botella de CPU (crear DOM de todas las tarjetas) sigue siendo el de jefe19 16/12.
- Si sigue creciendo: troceo por carga diferida (más riesgo, cambia el flujo de búsqueda).
