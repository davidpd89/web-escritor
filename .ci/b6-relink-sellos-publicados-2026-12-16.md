# b6 — Relink de sellos en libros ya publicados (16/12/2026)

**Respuesta a la duda**: NO. `publisher_for` (en `catalogo_amazon.aplicar`) solo se aplicaba a altas nuevas. `editoriales_desde_libros.py` sí enlaza publicados, pero ningún workflow lo ejecuta y además usa el directorio «relevante», no el enlazable.

**Cambio**: `catalogo_amazon.relink_published` + llamada en `aplicar` (tras altas y microcorrección): todo libro publicado sin enlace cuyo sello resuelve con `publisher_for` (directorio enlazable o catálogo) se enlaza; informa `sellos_reenlazados`. Idempotente, no crea fichas, no toca libros ya enlazados. Cubre la clase, no solo los 102 (Amarante 49, Épeiron 42, Letra R 8, Vanadis 3); esos se repararán en la próxima carga una vez fusionada #2376 + esta.

**Verificado (local)**: 161 tests pasan (catalogo_amazon con 3 nuevos, editoriales_desde_libros, reparar_en_origen, cobertura, gh_listas, publishers).
**No verificado**: ejecución real de la carga (no se lanzó); CI de la PR; que los 102 queden en 0 tras la carga.

**Pendiente**: CI + auto-merge; apilada sobre #2376 (rama `b6/enlazar-sellos-existentes`); comprobar tras la carga que no quedan sin enlace sellos con ficha.

**Prompt**: «Tras fusionarse las PR b6, mira el informe de la carga (`sellos_reenlazados`) y cuenta libros publicados sin enlace con sello con ficha; debe ser 0.»
