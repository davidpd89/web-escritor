# samuel35 · Kindle/Audible/tapa dura que Amazon tiene y la web no (14/12/2026)

## Hecho
- Medición real (`scripts/muestra_formatos_amazon.py medir 220 35`, semilla 35, 220 publicados sin ebook o sin audio; verdad = selector de la ficha de Amazon.es):
  - 156 con ficha legible; **48 formatos digitales reales que la web no tenía en 42 libros** (36 Kindle, 12 audiolibros).
  - Causa por clase: 28 cadencia (le tocaba buscar y aún no se había buscado: backfill de 1200/día), 11 título con paréntesis o subtítulo, 7 título/autor no casan, 2 sin oferta con precio. Páginas nunca leídas: 180 de 220; Kindle nunca buscado: 14.
  - Método anterior recuperaba 28 de 48 y, aun así, solo cuando le tocaba el turno; el nuevo recupera 46 de 48 con precio y los 2 restantes (Audible/Kindle sin oferta con precio) entran ahora sin precio.
  - Peticiones por libro: 2,34 antes, 1,94 después.
- Arreglo por clase en origen:
  1. `getVariations` (Creators API) del ASIN de la edición: una petición da todos los formatos del libro sin depender de título ni autor (`CreatorsPrices.variations`, `family_of`).
  2. Kindle/Audible de la familia sin precio entran sin precio (`add_unpriced_digital`), como ya hacía la lectura de la ficha.
  3. Relleno por cambio de método sin tope de libros: solo tiempo de la carga (`BACKFILL_MINUTES=90`) y el ritmo de Amazon (1,1 s/petición, 429). `DISCOVERY_METHOD_DAY` = 15/12 para que todo el catálogo se revise con el método nuevo.
  4. Editorial/colección pegada al título («… (INCIPIT EDITORES)»): detector único `reading_titles.editorial_al_final`, reparador `editorial_en_titulo` en `scripts/reparar_en_origen.py` (1631 libros publicados afectados).
- Contrato: `tests/test_amazon_formatos_verificados.py` + `tests/fixtures/formatos-amazon-verificados.json` (muestra verificada con la ficha y getVariations del día). Falla si un formato verificado no llega al libro, si la carga inventa uno o si el caso de control 9788417528973 pierde su Kindle B0HS6PV9TV. También `tests/test_amazon_variaciones_formatos.py` y `tests/test_reading_title_editorial.py`.
- Lecciones nuevas en `config/lecciones.json`: `formato-digital-perdido-por-busqueda-de-titulo`, `editorial-pegada-al-titulo`.

## Comprobado
- Tests nuevos/modificados (formatos verificados, variaciones, formatos perdidos, formatos digitales, título con editorial, reparar_en_origen, lecciones): 55 pasan. Caso de control con Kindle tras la carga: sí (test).
- 33 de los 47 ficheros que importan los módulos tocados, uno a uno (el resto, a la CI del PR): pasan salvo 2 que necesitan el sitio generado (fichas publicadas), ausente en el worktree.

## Fallos / límites
- La repetición de la muestra (después) no es utilizable: Amazon dejó de servir el selector de la ficha tras las lecturas anteriores (2 de 220 legibles), así que no hay verdad con la que comparar. Las cifras «después» salen del contrato con la muestra guardada: 48 de 48 formatos de la muestra llegan al libro, 0 inventados.
- Varios tests de `tests/` fallan al recolectar en un worktree sin build (faltan `pagefind/…`); no tienen relación con el cambio.

## Pendiente
- Primera carga nocturna con `DISCOVERY_METHOD_DAY=15/12`: comprobar en su informe cuántos libros rellenó y si `relleno_cortado_por_tiempo` se activa.
- Repetir la muestra cuando la ficha vuelva a ser legible.

## Prompt para continuar
«Lee .ci/samuel35-formatos-kindle-audible-2026-12-14.md. Mira el informe de la carga nocturna del 15/12 (relleno por getVariations) y repite `muestra_formatos_amazon.py medir 220 35` para las cifras después; repara por clase lo que falte.»
