# D4 tarea 7: «Compara las ediciones» en la ficha (23/12/2026)

Rama `feat/d4-compara-ediciones` (worktree `.worktrees/d4-ediciones`). Diseño aprobado por David el 23/12 (tablero
«Tarea 7»). Plan: `.ci/posicionamiento-d4-2026-12-23.md`, tarea 7. La maqueta (artefacto de claude.ai) no se pudo abrir
desde la sesión del trabajador: se ha implementado la especificación escrita del encargo.

## Recuento (datos de origin/main, 23/12)

- **205 obras** con 2 o más ediciones publicables (registro `data/reading-works.json`, solo obras `verificada`, las
  mismas de `exampleOfWork`), con **453 ediciones**: 178 obras de 2, 18 de 3, 4 de 4, 4 de 5 y 1 de 7. Las 5 con 5 o
  más ediciones salen con desplazamiento lateral.
- Datos en esas 453 ediciones: páginas 444, editorial 453, fecha 452, precio del propio formato 441,
  **traductor 0 y extras (otros papeles) 0**. Las filas «Traducción» y «Extras» y la pregunta «¿Quién traduce cada
  edición?» no salen todavía: aparecerán solas cuando la auditoría de Amazon rellene `traductores` y `otros_papeles`.

## Cambios

- `scripts/build-reading-catalogue.py`: `edition_compare` (tabla tras el artículo de la ficha), `edition_faq`
  («Preguntas sobre las ediciones» al final, antes de «Volver al catálogo») y `edition_faq_schema`. Columnas de la más
  reciente a la más antigua (iguales en la ficha de cada edición); cabecera con portada, editorial, subtítulo de la
  edición (lo que el título añade al común) e insignias (Novedad, La más económica, Para regalar; con empate o sin
  dato, ninguna). Filas Formato, Páginas, Precio (oferta vigente del formato de la propia edición), Traducción,
  Extras, Publicada, Qué la distingue (solo diferencias comprobadas) y «Ver en Amazon» con `amazon_destination` (el
  helper de las tarjetas, con tag) y `rel="sponsored nofollow noopener noreferrer"`. Fila vacía en todas las columnas,
  fuera; celda sin dato, «—». El ISBN no se pinta en el bloque.
- JSON-LD: `workExample` de la obra pasa de solo `@id` a nodo por edición con isbn, bookFormat, numberOfPages,
  datePublished, publisher, inLanguage, translator (si consta) y offers (precio, EUR, availability, url de afiliado).
  Sin `name` (evita choque obra/edición homónima en check-canonical-entity-ids) y sin valoraciones. FAQPage
  `<canónica>#preguntas-ediciones` con las mismas preguntas visibles.
- Excepción acotada a la retirada de FAQPage (A.7/K.2), decidida por David: `scripts/check-recomendaciones-no-faqpage.py`
  (`allowed_faq`) y `tests/test-faq-schema-retirement.py` admiten solo ese nodo y solo en `recomendaciones/libros/`.
- `assets/reading-catalogue.css`: cabecera blanca, 2–4 columnas repartidas, desde 5 y en móvil (≤700px) desplazamiento
  lateral con la primera columna fija. La versión `?v=` la sube regenerar-pr.
- Contrato nuevo `tests/test_comparador_ediciones.py` (sintético): 2, 3 y 5 ediciones; sin obra no hay bloque; ISBN
  fuera del texto visible y dentro del JSON-LD; workExample completo y sin valoraciones; FAQPage igual a lo visible y
  guardián con la excepción; pregunta y fila sin dato no salen; «—» en celda sin dato; insignias; botones con tag.

## Verificaciones

- `tests/test_comparador_ediciones.py` (9) y `tests/test_reading_works.py -k json_ld` (con la aserción de
  `workExample` actualizada): pasan en local. `py_compile` de los ficheros tocados, bien.
- `puerta_previa.py --lista`: 122 contratos (>50) → no se corre en local; la cubre Actions.
- No comprobados en local (se atascaban >10 min en el worktree parcial con la máquina cargada; quedan para Actions):
  `test-faq-schema-retirement.py`, `check-recomendaciones-no-faqpage.py` sobre el árbol, `test_reparar_en_origen`,
  `test_gh_listas`, `test_git_rutas_nul`, `test_builders_versiones_vigentes`, `test_check_reading_data_cobertura`.

## Pendientes

- Regenerar las fichas por Actions (regenerar-pr) y CI de la PR: no comprobado por el trabajador (termina sin esperar).
- Sigue visible la fila «ISBN-13» de «Más datos de la edición» de la propia ficha (no es parte del comparador); si
  David quiere el ISBN solo en datos estructurados en toda la ficha, es otra tarea.
- Traductor y extras: los rellena la auditoría de Amazon (sin inventar).
