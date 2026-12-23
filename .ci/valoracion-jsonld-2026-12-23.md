# Valoración externa fuera del JSON-LD (D4, tarea 9, solo datos estructurados), 23/12/2026

Origen: `.ci/posicionamiento-d4-2026-12-23.md`, tarea 9. No se toca nada visible: la nota de Amazon en las tarjetas es
diseño de David. Los procesos de fichas siguen desactivados.

## Cambios
- Nuevo contrato `tests/test_valoracion_externa_fuera_jsonld.py`, con libros sintéticos:
  - una ficha con nota de Amazon y de Goodreads en el mercado sintético (`market_payload`) y sin opiniones propias no
    lleva `aggregateRating`, `review` ni ninguna clave de valoración, y ni la nota (4,3 / 3,7) ni el recuento
    (98765 / 54321) aparecen en el JSON-LD; tampoco sin el fichero de aprobadas ni con opiniones de otro libro;
  - con dos opiniones propias aprobadas (5 y 2), solo el `Book` lleva `aggregateRating` = 3,5 sobre 2 y los dos
    `Review`, sin cifras externas;
  - guarda estática: `'aggregateRating'` y `'@type':'Review'` salen una sola vez en el builder, dentro del
    `if reviews:` de `render_book` (que viene de `approved_reviews_for`), sin `amazon_ratings`, `market_payload`,
    `stars_line` ni goodreads; ningún otro generador de `scripts/` emite `aggregateRating`;
  - sitio materializado (si existe): las fichas con `aggregateRating` no superan a las que tienen opiniones aprobadas.
- Builder sin cambios: la auditoría no encontró fugas (abajo).

## Auditoría y cifras
- `scripts/build-reading-catalogue.py`: `review`/`aggregateRating` solo en `render_book`, desde
  `data/reading-reviews-approved.json` (hoy 0 opiniones aprobadas). `amazon_ratings()` solo alimenta `stars_line`
  (HTML visible) y `best_selling` (qué portada representa a un sello). Ningún JS de `assets/` inyecta valoraciones.
- Fichas con `aggregateRating`: **antes 0, después 0** (no había fuga que corregir).
  - Producción, 23/12: 0 de 40 fichas muestreadas de 5 sitemaps de libros, y 0 en `/recomendaciones/`, que sí muestra
    la nota de Amazon visible («4,7 de 5 estrellas, 10.212 valoraciones»).
  - Sitio materializado del checkout principal (09/11, 2.241 fichas): 0 con `aggregateRating`, 0 con `Review`.
  - Esperado por el código: tantas como libros con opiniones aprobadas = 0.

## Verificaciones
- `tests/test_valoracion_externa_fuera_jsonld.py`: 7 pasan, 1 se salta (sitio sin materializar en el worktree).
- Mutación: añadir al builder un `aggregateRating` con la nota de Amazon deja 4 tests en rojo; revertido.
- Previos al push (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`,
  `test_git_rutas_nul`): 54 pasan. `python scripts/puerta_previa.py`: 9 contratos en verde.

## Fallos / pendientes
- El build completo del catálogo en el worktree no terminó dentro del plazo de 10 min de la herramienta (primero esperó
  el cerrojo del build pesado de otro worktree); por eso la parte del sitio materializado se mide en producción y en
  el checkout viejo, y en CI el test la cubre donde el sitio esté construido.
- Pendiente de la tarea 9 (no en esta PR): la parte visible («4,6/5 en Amazon (N valoraciones), fecha», solo si es
  fresca ≤ 30 días) es diseño de David.
- CI de la PR sin esperar (la sigue el jefe).
