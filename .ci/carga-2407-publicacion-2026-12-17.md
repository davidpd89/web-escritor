# Carga 16->17/12: por qué `reading-catalogue-publication` está en FAIL en la PR #2407 (17/12/2026)

## Veredicto
**Consecuencia de un rojo que ya tiene main, no un fallo de la carga ni del publicador. No se ha tocado nada.**

## Cadena comprobada
- `reading-catalogue-publication` lo deja `scripts/publish-reading-refresh.py:148` cuando `publication.publish_generated` lanza `RuntimeError` (un workflow lanzado por el publicador termina en fallo). Estado en el commit `848e1c3` de la PR: `failure`, 05:52:17Z. Es la consecuencia, no la causa.
- Único workflow lanzado en fallo sobre la rama de la PR: **Recommendations browser QA**, run 49981269376 (workflow_dispatch, 05:08Z). Los demás (Pinterest RSS, enlaces externos, intake) en success; los checks de PR de la rama pasan o siguen en cola.
- Cuatro pasos de ese run fallan con aserciones concretas:
  - `qa/reading-commerce-browser.mjs`: enlace Goodreads `search?q=9788498382372`, se esperaba `/book/isbn/<13 dígitos>`.
  - `qa/catalogue-mobile-discovery.mjs`: «abrir Filtros desplaza la búsqueda» (282 frente a 261).
  - `qa/catalogue-facet-count-parity.mjs`: «grupo=novela: la etiqueta promete 5353 y el contador dice 5.353 libros» (parseo 5 frente a 5353).
  - `qa/reading-upcoming-browser.mjs`: «hay más de una página de próximos: 1.787 libros».
- **Los mismos fallos, con los mismos valores (282/261, 5/5353, goodreads search), salen en main sin esta PR**: push a main 49963776306 (02:59Z, commit `8821b25`, antes de que existiera la PR) y el intento anterior de la PR 49976021129. Recommendations browser QA lleva en fallo en main (push) todo lo consultado desde el 15/12 (49618223901, 49655296132, 49775080297, 49852133175, 49914694878, 49963776306). Es independiente de los datos de #2407.
- No es el rojo de #2409 (ese es `salida-qa.mjs` en `compartir-metadatos-browser`, `pwa-formularios-recorrido`, `recorrido-listas-tematicas`, que no están en la lista de fallos de este run). Tampoco es cola de runners: el run terminó y falló por aserciones.

## Qué NO se ha hecho (y por qué)
- No se ha parcheado la PR del bot ni usado `--admin`.
- No se ha abierto PR de arreglo: no hay defecto en el script/contrato que produce el fallo de publicación (se comporta como diseñó: marca fallo si un QA obligatorio falla). Arreglar de verdad son cuatro roturas de QA/UI de main en un área con PR abiertas (#2383 buscador, #2381 QA clics, #2370 recorrido móvil, #2403 ya fusionada «Aplicar filtros»), tarea separada para el jefe.
- Workflow `.github/workflows/recommendations-browser-qa.yml` tiene cambios locales sin commit en el checkout principal (de otro trabajador); no se han tocado.

## Pendiente (decisión del jefe)
1. Tarea nueva: dejar verde Recommendations browser QA en main (los 4 pasos de arriba, empezando por qué dejó de salir `book/isbn/` en el enlace Goodreads de `reading-commerce-browser` y el parseo `5.353` de `catalogue-facet-count-parity`). Hasta entonces cualquier PR de datos acabará con `reading-catalogue-publication` en FAIL.
2. Cuando main esté verde en ese workflow, la carga siguiente regenera; #2407 y su fusión quedan bloqueadas mientras tanto.

## Enlaces
- PR: https://github.com/davidpd89/web-escritor/pull/2407
- Run fallido en la PR: https://github.com/davidpd89/web-escritor/actions/runs/49981269376
- Mismo fallo en main: https://github.com/davidpd89/web-escritor/actions/runs/49963776306
- Rojo #2409 (distinto): https://github.com/davidpd89/web-escritor/pull/2409

## Procesos
Sin procesos temporales, navegadores ni worktrees creados.
