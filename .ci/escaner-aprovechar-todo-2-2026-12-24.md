# Escáner de fichas: aprovechar todo (2.ª parte), 24/12/2026

Fila: `.ci/pendientes/formatos-precios/2026-12-22-escaner-de-fichas-aprovechar-todo.md`.
Base: inventario de #2817 (fusionada el 23/12). El informe `.ci/escaner-aprovechar-todo-2026-12-23.md` que citaba la
fila no llegó a main; el inventario vivo es `docs/amazon-campos.md` (§5 y §8.0).

## Campo → dónde se usa ahora / por qué no

| Campo | Dónde se usa ahora | Por qué no (si no) |
|---|---|---|
| `amazon_libro_popular` | Ficha de autor, sección «Su obra en este catálogo»: «De sus libros en este catálogo, el más popular en Amazon es <enlace>». Solo si el libro es suyo aquí y tiene más de uno. | — |
| `amazon_total_libros` | Misma sección: «Su página de autor en Amazon recoge N títulos…», solo si supera los que tenemos. | — |
| `amazon_autor_id` + `amazon_leido` | JSON-LD `Person.sameAs`: `https://www.amazon.es/stores/author/ID`, sin etiqueta de afiliado, solo si el escáner leyó la página. | — |
| `amazon_biografia` (+ `amazon_biografia_origen`) | No se pinta. | Hay que resumirla con voz propia (nunca copiar, ADR 0011): es trabajo de la tubería de textos de autor, que sigue parada. El test comprueba que no aparece copiada. Pendiente: pasarla como evidencia cuando se reanuden los textos. |
| `amazon_libros` | No se pinta. | La ficha ya lista todos sus libros del catálogo (por nombre). Usarla para añadir libros con otra grafía de autor pide revisar homónimos; la lista completa con orden de Amazon es diseño, **para David**. |
| `tambien_compraron` / `tambien_vieron` | Ya en «Libros relacionados» (§8.0, `amazon_related`). | — |
| `numero_paginas`, `idioma` | Ya en JSON-LD del libro (`numberOfPages`, `inLanguage`) y en la ficha. | — |
| `sameAs` del libro | Sigue solo con `fuente_bibliografica_url`. | Una ficha de tienda no es identidad del libro; no se añade Amazon. |
| Otras ediciones en otros idiomas / banderas | — | No se capturan aún (`otras_ediciones` pendiente en `CAMPOS_FILA`). Banderas: diseño, **para David**. |
| Nº de más vendidos por género al filtrar | — | No se captura (`mas_vendidos_en` → semillas de carga, pendiente). Pintarlo al filtrar: diseño, **para David**. |

**Para David (diseño):** bloque propio del libro más popular y de la lista completa en la ficha de autor, banderas de
idioma, nº de más vendidos al filtrar, «también compraron» como bloque propio.

## Cambios

- `scripts/build-reading-catalogue.py`: `amazon_author_line` y `amazon_author_sameas`, llamadas desde `render_author`.
- `tests/test_autor_amazon_escaner.py`: un test por campo + contrato (cada campo de `amazon_autores.CAMPOS_AUTOR`
  tiene destino en la web o motivo en este informe).

## Verificaciones

Ver el final de la sesión (tests locales y puerta previa) en la PR.
