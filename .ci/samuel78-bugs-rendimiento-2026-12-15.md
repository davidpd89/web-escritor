# samuel78 — ronda exploratoria de rendimiento como lector móvil (15–16/12/2026)

Método: `qa/rendimiento-lector-movil.mjs` (Chromium propio, 390x844, DPR 1, CPU x4, 4G simulada por CDP) contra
https://davidportodiaz.com, 5 páginas por tipo (portada 1, catálogo 5, ficha 5, autor 5, editorial 5, género 5,
artículo 5, herramienta 5 = 36 páginas). `qa/rendimiento-cls-detalle.mjs` da cada layout-shift con sus rectángulos.
Resultado crudo: `artifacts/rendimiento-lector/informe.json` (no versionado). Chromium cerrado al terminar.

## Resumen de lo medido

| Tipo | LCP | CLS | TBT | Peso | Peticiones |
|---|---|---|---|---|---|
| portada | 4,2 s | 0 | 0,6 s | 1,5 MB | 53 |
| catálogo | 2,9–4,9 s | 0 (editoriales 0,10) | 0,1–2,7 s | 0,7–2,1 MB | 46–67 |
| ficha | 3,5–4,1 s | 0 | 0,5–0,8 s | 1,9 MB | 54 |
| autor / editorial / género | 2,3–4,0 s | 0 | 0,05–2,2 s | 1,5–2,0 MB | 30–66 |
| artículo | 1,9–2,6 s | ≈0 | 0–0,2 s | 1,6–2,5 MB | 40–48 |
| herramienta | 1,7–2,1 s | 0 | 0–0,4 s | 1,5 MB | 32–37 |

0 respuestas 4xx/5xx, 0 errores de consola, 0 desbordes horizontales, 0 imágenes sin width/height, 0 imágenes bajo
el pliegue sin `loading=lazy`, 0 imágenes grandes con lazy.

## Arreglado

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| CLS 0,10 en `/recomendaciones/editoriales/` (el bloque «Mostrar/Ordenar» y la rejilla saltan 28 px a los ~5 s) | `node qa/rendimiento-cls-detalle.mjs /recomendaciones/editoriales/` (3 de 3 ejecuciones: 0,101–0,102) | El HTML estático decía «Mostrando 1–866 de 866 sellos» y el JS lo cambia a «863 sellos» (solo publicados). El texto largo no cabía junto al enlace «Ver sellos con próximos lanzamientos» en 390 px y pasaba a otra línea; al acortarse, el enlace y el recuento compartían fila. Clase: texto estático que el JS sustituye con otra forma. | `hub_static_count()` en `scripts/build-reading-catalogue.py`: en la primera página el recuento estático es el que pintará el JS (`863 sellos`, puntos de millar, solo publicados); las páginas 2..N conservan el rango. Lo usa `render_hub_index`, así que arregla autores y editoriales. | `tests/test_indices_componente_comun.py::test_el_recuento_estatico_de_la_primera_pagina_es_el_que_pinta_el_js` |

El HTML publicado se regenera con la carga/builders: el CLS bajará cuando se regenere el índice (no se tocó HTML generado a mano).
No se tocaron assets JS/CSS, así que no hay bump de `?v=`.

## Sin arreglar (motivo)

| Hallazgo | Motivo |
|---|---|
| `assets/page-order.generated.js` 1,18 MB en TODAS las páginas (también herramientas y artículos): es el 60–75 % del peso | Ya lo resuelve la PR abierta #2314 (samuel58, trozos de 512). No se duplica. |
| Los assets con `?v=` llegan con `cache-control: public, max-age=0, must-revalidate` (todo CSS/JS versionado se revalida en cada visita) | Es cabecera de Cloudflare/hosting; fuera de alcance (no tocar Cloudflare ni workflows). Recomendación: `max-age=31536000, immutable` para URLs con `?v=`. |
| TBT alto en índices con JS pesado: `/recomendaciones/editoriales/` 2,7 s, astiberri 2,2 s, `/recomendaciones/` 0,9 s (`reading-catalogue.js` une las 866 tarjetas y las indexa con CPU x4) | Cambio de arquitectura del catálogo (zona de samuel70/catálogo), no barato. |
| Imágenes servidas mucho mayores que su caja: portada `samuel_entre_mundos_3d.avif` 1530 px en caja de 183 (x8,4; 51 KB), `manecillas-del-recuerdo-3d-transparent.webp` x2,9–3,8; artículo de la Feria: 5 fotos de 1500 px en caja de 348 (180–355 KB cada una, la primera con `loading=eager`) | Requiere generar variantes redimensionadas y `srcset`/`sizes` (pipeline `build-image-format-ladder.py`); no es un atributo barato. Pendiente. |
| Vídeo del hero de portada (`hero-tinta-david-porto.mp4`, 616 KB) y LCP de portada 4,2 s con poster | Diseño aprobado; anotado. |
| Hueco vertical grande en las tarjetas de editorial en móvil (tarjetas de 2 columnas con una sinopsis muy larga al lado: la vecina queda con ~200 px en blanco) | Diseño/disposición; anotado. |
| Falsos positivos de mi auditoría: `guia-web.js`, `v1-editorial-interior-v4.js`, `be.js` de Metricool y varios CSS aparecen en `<head>` sin `defer` | Los inserta JS en caliente (asíncronos). El HTML estático no tiene scripts bloqueantes. No es fallo. |

## Verificaciones

- `python -m pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_indices_componente_comun.py`: verde (11 en indices).
- `tests/test_reading_publisher_pages.py`: 7 fallos que también fallan sin mi cambio (el worktree ligero no tiene `recomendaciones/index.html`); no comprobado en completo, lo cubre la CI.
- NO comprobado: que el CLS baje a 0 en producción (requiere regenerar el índice y desplegar). Vuelve a pasar `qa/rendimiento-cls-detalle.mjs /recomendaciones/editoriales/` tras el despliegue.

## Continuar

Prompt: «En web-escritor, tras el despliegue de la PR samuel78, ejecuta `node qa/rendimiento-cls-detalle.mjs /recomendaciones/editoriales/` y confirma CLS 0; después, si #2314 ya está en main, repite `qa/rendimiento-lector-movil.mjs` y mira el peso por página.»
