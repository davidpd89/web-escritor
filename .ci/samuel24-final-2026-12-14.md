# samuel24: informe final, 14/12/2026

Trabajo autónomo mientras David dormía. Una tarea tras otra, cada cambio en su worktree y su PR con auto-merge.

## Hecho (con enlaces y cifras)

1. **Medición de #2241 (índice JSON del catálogo), móvil 390x844** — #2251 (script `scripts/medir-catalogo-movil.mjs` + `.ci/medicion-indice-catalogo-2026-12-14.md`).
   Primer filtro («quijote»): 3,6–6,6 s y 11,8 MB (261 páginas HTML) → 1,1 s y 1,6 MB (17 páginas). Sesión completa 12,8 MB → 2,5 MB.
   Género, formato, fecha, orden y paginación: mismos resultados antes y después (quijote 19, historia 1845, Kindle 5343,
   desde 2024 18962), 0 errores JS, 150–500 ms. **Sin regresión.** Aclarado: 25.127 es el total estático y 23.258 el filtrable (1.869 con fecha futura, vista «publicados»).
2. **Carga nocturna 14/12.** El run 49194337627 **no estaba atascado**: esperó 3 h a la concurrencia del anterior (49184414269, que
   trasladó #2215 → #2247), hizo el traslado a un main nuevo, abrió #2253 (bot `web-escritor-reparador`, sustituye a #2247, 994 ediciones) y
   esperó su CI. **Terminó en rojo por dos QA que ya fallaban en main**, no por la carga:
   - `qa/catalogue-filter-parity.mjs`: 20 de 160 consultas sin paridad. Causa raíz: #2238 (mía, de la sesión anterior) añadió al motor del
     navegador el desempate «portada real antes que provisional» y no al oráculo `qa/catalogue-filter-reference.mjs`; la paridad solo corre
     en el carril de datos.
   - `qa/guia-web-browser.mjs`: un paso de más en `/recomendaciones/editoriales/` a 390 px tras #2242.
   Arreglo: #2258 (fusionada). Verificado contra producción: 170 consultas de paridad OK (antes 20 de 160 en rojo). Control de clase:
   `tests/test_catalogue_oracle_desempate.py` + lección `oraculo-de-paridad-distinto-del-motor` en `config/lecciones.json`.
   El run encadenado 49211863641 terminó en verde sin cargar: es de día (08:52) y «lo aplazado entra la noche siguiente» (`scripts/noche.py`).
   #2247 está cerrada por la propia cadena (sustituida por #2253). #2215 ya estaba cerrada.
3. **Editoriales con sus libros** — #2252 (fusionada). Fuente: **Wikidata** (CC0), propiedad P3035 «prefijo de editor del ISBN»
   (4.397 entidades descargadas con SPARQL; ver ronda GPT 3). Se descartó Open Library (ya descartada para autores) y el dataset de la
   Agencia Española del ISBN (solo XHTML y sin licencia de reutilización confirmada; pedir volcado a agencia@agenciaisbn.es).
   Emparejamiento sin inventar: nombre exacto normalizado **y** una segunda señal (algún libro del catálogo de esa editorial con ISBN de
   ese prefijo, o la misma web). Resultado sobre las 298 fichas de editorial: **31 confirmadas**, 6 dudosas (sin publicar), 261 sin
   candidato en Wikidata. Se publica `sameAs` en el JSON-LD de las dos plantillas de editorial. Sin fichas nuevas desde el catálogo.
   Los libros ya se enlazan a su editorial por `editorial_slug` / `editorial_catalogo_slug`: 11.888 de 25.127 libros (47 %); el resto son
   3.226 sellos sin ficha (cola larga: Lulu, Legare Street…), que no se crean.
   Código: `scripts/editoriales_wikidata.py`, `data/editoriales-wikidata.json`, tests (10 + 2). Fallos de la CI encontrados y cubiertos en el camino:
   `FUENTES` de `materializar_generados.py` (lo arregló el reparador) y el control `check-wikidata-sameas.py`, que exige verificar cada QID:
   ahora acepta un QID de editorial solo en la página de esa editorial y confirmado por dos señales (mismo patrón que los autores).
4. **Ficha del libro (diseño + UX + SEO)** — #2254 (fusionada). Ronda GPT 4 antes de implementar. Estado real de la ficha: ya tiene
   Book + WebPage + BreadcrumbList, canonical, og:*, un h1, Offer solo con precio comprobado, enlaces a autor/editorial/saga cuando existe
   la ficha, y migas. Lo que sí fallaba: títulos con espacio antes de «:» (53 fichas, «A bordo de sí misma :los relatos…»).
   Causa raíz: `clean_title` solo colapsaba espacios; ahora pega los dos puntos entre letras para todas las fuentes y se migraron los 53 títulos
   (las URL no cambian). Control: `tests/test_titulo_dos_puntos.py` (recorre todo el catálogo publicado, registrado en `DATA_CONTRACTS`) y
   lección `titulo-con-espacio-antes-de-dos-puntos`. SEO con UA de navegador: `scripts/seo_fichas_produccion.py` (title, description,
   canonical, h1, og:title, JSON-LD Book/Offer, hreflang, enlaces internos); sobre 40 fichas de producción **0 fallos y 0 enlaces rotos**.
   No se tocó el diseño visual (solo lo aprobado por David); las propuestas de GPT que cambian diseño quedan en `.ci/gpt-rondas-2026-12-14/`.
5. **Rondas GPT 3 a 5** (3: fuente de editoriales; 4: ficha; 5: catálogo móvil) guardadas en `.ci/gpt-rondas-2026-12-14/`.
   Las respuestas se comprobaron antes de usarlas (P3035 y la consulta SPARQL se ejecutaron de verdad; las tablas de latencia de motores de
   búsqueda GPT las marca como estimaciones y no se han tomado como cifras). Recomendación aceptada para más adelante: el índice
   autocontenido (campos de la tarjeta en el JSON + una `<template>`) elimina las 17 peticiones HTML por búsqueda. No se hizo ahora:
   toca el DOM de las tarjetas que lee la paridad y es un cambio grande.

## Comprobado
- Medición y paridad contra producción (ver arriba); tests nuevos pasan en local y la CI de #2251, #2252, #2254 y #2258 pasó y fusionó.
- Wikidata: la propiedad y la consulta existen y devuelven datos reales (9.855 filas, 4.404 entidades).
- **Producción tras el despliegue de `cbf449d` (13:02 Madrid, Deploy Pages 49270174974 en verde)**, curl/urllib con UA de navegador:
  - `scripts/seo_fichas_produccion.py --n 60 --semilla 7`: 60 fichas, 0 fallos, 422 enlaces internos distintos, 0 rotos en la muestra.
  - Ficha `decir-la-intimidad-…-9788491925682`: h1 y title ya sin espacio antes de «:» («Decir la intimidad: o la presencia…»).
  - JSON-LD de editoriales con `sameAs` de Wikidata en las dos plantillas (`/editoriales/editorial-anagrama/` → Q8772125;
    `/recomendaciones/editoriales/lumen/` → Q88979926).
  - Índice del catálogo y filtros: medidos antes (producción) y paridad de 170 consultas OK.

## Fallos encontrados y su control
| Fallo | Causa raíz | Control |
|---|---|---|
| Paridad del catálogo 20/160 en rojo (carga) | motor y oráculo con distinto desempate (#2238) | `tests/test_catalogue_oracle_desempate.py` |
| Guía de editoriales en móvil | #2242 cambió la página, la guía no | expectativa actualizada (sin test nuevo: la propia QA es el control) |
| Títulos con espacio antes de «:» | `clean_title` no normalizaba puntuación | `tests/test_titulo_dos_puntos.py` + `DATA_CONTRACTS` |
| `FUENTES` sin `editoriales_wikidata.py` | builder importa módulo nuevo | ya lo cubría `test_materializar_generados` (saltó, lo arregló el reparador) |
| sameAs de Wikidata sin verificar | el control exige verificación por QID | verificador de editoriales + test |
| Cada nuevo test «por libro» debe estar en `DATA_CONTRACTS` | puerta de datos | ya lo cubría `test_check_reading_data_cobertura` (saltó) |
| Lección de método: edición con Python en la herramienta Bash pierde `\b`/`\n` en cadenas | escapado del shell | usar `chr(92)` o la herramienta Edit |

## Pendiente (lo que NO está hecho ni comprobado)
- **Orden de carga por autor, `nodos_sin_mapear`, fichas/fotos/resúmenes de autores, nuevos autores desde Amazon + Creators API:
  no verificable hoy.** Los dos runs del 14/12 no hicieron consulta (el primero trasladó y esperó CI, `consulta_pendiente: 1`; el
  encadenado es de día y no carga) y el artefacto `reading-intake-review` no trae `fallos-*.json`. Se verifica con la carga de la
  noche 14→15 (01:17 Madrid). Datos estáticos de hoy: 22.621 autores en el catálogo, 3.650 con ficha, 3.656 fichas con descripción,
  771 con Wikidata, 505 con foto, 411 pendientes de probar en Wikipedia. No existe `bucle_fichas.log`.
- **#2253** (994 ediciones, bot) sigue abierta, sin auto-merge: la propia carga la pone al día en la noche 14→15 (#… «la PR de datos por detrás
  de main se pone al día»). No la toqué a mano para no romper la regeneración de páginas e índices.
- **`gh pr list` no queda vacío**: hay 9 PR abiertas de otras sesiones/trabajadores (#2250, #2255–#2257, #2260–#2264) más #2253.
  No son mías y no las he cerrado ni rebasado.
- Rondas GPT 6 a 10 no hechas (solo 3, 4 y 5): con la carga sin verificar no hay estado real que criticar para la ronda de carga.
- Worktrees de la sesión anterior `.worktrees/s19-*` (6): borrarlos requería `--force` (dos tienen cambios sin confirmar) y el
  clasificador de permisos lo denegó; quedan para que lo decida David. Los míos (`s24-*`) se limpian al cerrar. Los directorios
  `descubrir`, `hidratar`, `s22-indice`, `s22-r2239` estaban vacíos y se eliminaron; `escalon`, `jer2`, `edit` ya no existían.
- Índice autocontenido del catálogo (0 peticiones HTML al buscar) y particionado/hash del índice: propuesto, no implementado.

## Procesos
Sin procesos propios abiertos (Chromium de Playwright cerrado en cada medición; consultas a ChatGPT por el 9263 del usuario, sin abrir pestañas propias).
Sigue activo todo lo del usuario (Edge 9224/9240/9261/9263/9265) y las ejecuciones remotas: la carga nocturna y la CI de las PR ajenas.

## Prompt para chat nuevo
«Lee .ci/samuel24-final-2026-12-14.md. Con el artefacto `reading-intake-review` y el log de la carga de la noche 14→15, verifica el orden de
carga por autor, mapea `nodos_sin_mapear` en `AMAZON_SUBJECTS`, comprueba fichas, fotos y resúmenes de autores y que #2253 se haya fusionado.
Después, rondas GPT 6–10 y el índice autocontenido del catálogo.»
