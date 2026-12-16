# Ronda 92 · portadas e imágenes como lector (2026-12-16)

Rama `samuel92/bugs-portadas-imagenes`. Recorrido: `node qa/imagenes-portadas-recorrido.mjs publicada` (Playwright, escritorio 1280 y móvil 390, deviceScaleFactor 1).
Cobertura: portada, /libros/, catálogo (pág. 1-2), géneros, índices de autores y editoriales, 12 listas, 20 autores, 80 fichas (novedad, clásico, saga, sin precio, 20 con portada tipográfica de título largo) cruzadas con `data/reading-catalogue/libros`.
Medido por imagen: 4xx/5xx, `naturalWidth` 0, alt (vacío, inglés, duplicado del vecino, coherente con el título), hueco reservado y su proporción, `loading` bajo/sobre el pliegue, `srcset`/`sizes` en móvil, y en las `.pcover` texto fuera del marco, solape y `scrollHeight`.

## Fallos

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Salto de diseño en la antología «La memoria de las tierras del norte» | `/libros/`, imagen `david-porto-memoria-sinfondo.webp`: `width="420" height="640"` (0,66) y el fichero es 447×558 (0,80); el hueco reservado es ~76 px más alto que la imagen | atributos copiados de otra portada, sin cotejar con el fichero | `libros/index.html`: `width="447" height="558"` | `tests/test_imagenes_proporcion_attrs.py` (clase: cualquier `<img src="/assets/…">` de página estática con proporción distinta del fichero; falla antes, pasa después) |

## Comprobado sin fallo (146 + 109 + 86 páginas en tres pasadas)

- 0 respuestas 4xx/5xx y 0 errores de consola.
- 0 `naturalWidth` 0 tras recorrer la página entera; 0 portadas con alt que no case con el título de la ficha.
- 0 imágenes sin hueco reservado; 0 imágenes bajo el pliegue sin `lazy`; 0 principales con `lazy` (la portada de la ficha lleva `fetchpriority="high"`).
- Portadas tipográficas (`pcover`) con los títulos, autorías y sellos más largos: sin texto fuera del marco, sin solape, sin recorte.
- Falsos positivos descartados: alt vacío en miniaturas «Más del autor»/géneros (decorativas, dentro de un enlace con texto o `aria-hidden` con enlace gemelo: correcto); alt «inglés» = títulos en inglés de los libros; texto que desborda en `catalogue-card__cover` = la cinta «Novedad», recortada a propósito (diseño aprobado).

## Sin arreglar

- Portada (móvil): `samuel_entre_mundos_3d.avif` (1530 px, 51 KB), `manecillas-del-recuerdo-3d-transparent.webp` (700 px, 124 KB) y la foto de la feria (1086 px, 123 KB) se piden enteras en cajas de ~180-350 px. Van bajo el pliegue, con `lazy`, y no tienen `srcset`; reducirlas exige generar variantes y tocar `index.html`/`v1-home-editorial-v3.js` (zona de la ronda 78 de rendimiento). Anotado, no duplicado.
- «…— Tapa blanda · Editorial» en el alt de tarjetas con sello cortado: es la zona de #2338 (textos renderizados), no se toca.

## Entrega

- `qa/imagenes-portadas-recorrido.mjs`: base solo `publicada|local`, informe en `qa-artifacts/<basename>`, sin regex ambiguas.
- Pendiente: que la CI de la PR cierre en verde (lo comprobado en local: `test_imagenes_proporcion_attrs`, `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`).
