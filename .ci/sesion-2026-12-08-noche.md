# Sesión nocturna 07→08/12

## Cambios

- **#1942 (lote/noche-2026-12-08):**
  - Título sin coletilla en el ItemList del catálogo y de los géneros (`display_title`), igual que el Book de la ficha.
  - Test del Trinquete sin `git ls-files` directo.
  - Cubre el 54 % de títulos que llevan coletilla de colección.
- **#1941 (feat/guia-web):**
  - Referencias a v1-shell v40 actualizadas en las 3 páginas escritas a mano y guia-web.js en v2.
  - El aviso de la guía se aparta del foco (WCAG 2.4.11), con el mismo patrón que el banner de analítica (a515b0efd38).
- **#1943 (ci/qa-main-espera-cache):** fases 1c y 2a del ADR 0003 (los checks de la PR esperan la caché del `construir` de la puerta), más el arreglo del oráculo de búsqueda de `recommendations`. Tiene auto-merge.
- **ci/deploy-indexnow-fuera (rama subida; la PR se abre cuando quede un hueco):** en Deploy Pages, la derivación de IndexNow (~6 min del job `build`, run 47966215721) sale del camino crítico y pasa a un job `indexnow` paralelo a `deploy`, con `continue-on-error`. `build` solo sube el registro regenerado.
- **#1943 fusionada** (fases 1c y 2a del ADR 0003). Antes había que arreglar 3 rojos que bloqueaban:
  - Sonar S8264 (`actions: read` por job);
  - `generados-main` sin departamento en `data/expertos.json`;
  - el literal 1 del QA de búsqueda, que ahora se compara con el oráculo.
- **#1944 (ci/deploy-indexnow-fuera):** abierta con auto-merge, rebasada sobre main y con `actions: read` en el job `indexnow`.
- **#1941:** merge de main (conflictos de versiones en 2 páginas) y arreglo del reflow (030b9809f49). El aviso de la guía se creaba antes de cargar su CSS: sin la hoja no es fijo, se medía con una caja falsa y luego tapaba el foco (Home 1280x900, run 47987558801). Por clase de fallo:
  - espera a la hoja antes de crear el aviso;
  - ResizeObserver;
  - recolocación en el acto.
  - Versiones: guia-web v3 y v1-shell v41 (95 referencias).
- **#1941:** Sonar S9383 tras convertir funciones en promesas. Se arregla con `void` en las 3 llamadas sin await (01d49fa8153).
- **#1945 (fix/carga-normaliza-autores):** la carga 47962134295 paró con `ReglaRota: contratos sin resolver`. Una ficha nueva («Adolfo García Ortega») cambió la grafía canónica de un libro ya publicado (isbn-9791387641764, «Garcia»), y apartar libros nuevos no lo corrige. Ahora `assemble` ejecuta `normalize-reading-authors.py` antes de construir y de los contratos, y publica `data/reading-author-retirements.json`. Tiene test nuevo, que falla sin el cambio, y auto-merge. El reintento 47965899740 usa los mismos datos: probablemente falle igual, y el lote se recupera en la siguiente carga tras fusionar #1945.
- **Ramas listas sin PR:** `fix/isbn-prefijo` (reading-catalogue.js v59) y `chore/quitar-carga-en-curso`.

## Verificaciones

- Local: Trinquete y paginación estática. test_esperar_cache_main, test_lecciones y claves únicas pasan (14 passed).
- Actions: #1942 fusionada. #1941 verde salvo `reflow-sitewide`, todavía en cola. #1943 sigue en curso.
- Local: los tests de IndexNow y de deploy-pages pasan, también el contrato de materializar. Solo falla `huella`, que también falla sin el cambio en un worktree ligero.
- Deploy 47980925113 (sha 4d91fee): success. 8 min esperando runner (03:42 → 03:50), 14 min de `build` y 4 min de `deploy`.
- Batería de autores en producción: 3 fallos de 97 facetas.
  - La primera búsqueda («isabel allende») devuelve el listado inicial mientras sale «Preparando la búsqueda…». Puede ser la espera de la batería o la carrera del índice; sin investigar. Las búsquedas siguientes funcionan.
  - Con la consulta en blanco o tras desmarcar todo salen 24 por página, frente a 96 al cargar. Es el problema de UX ya conocido.
- Carga 47952908813: terminó en success y encadenó el siguiente lote (47980041514).

## Fallos encontrados

- #1941:
  - content-indexes: v1-shell desactualizado en 3 páginas y guia-web.js cambiado sin subir la versión.
  - reflow-sitewide: el aviso fijo tapaba el foco en Home.
- #1942:
  - Contratos Python: paridad del título en el ItemList.
  - Trinquete: `git ls-files` directo.
- En el worktree ligero no se puede usar `--sync-refs` ni `bump-asset-version`, porque materializan. Las versiones se suben a mano.

## Pendientes

- Cuando se fusione #1941 o #1943: abrir la PR de `ci/deploy-indexnow-fuera` (cuerpo listo) y después las de `fix/isbn-prefijo` y `chore/quitar-carga-en-curso`.
- Tras fusionar la de IndexNow: medir en el primer Deploy Pages cuánto dura `build` y comprobar que existe `indexnow-change-set`.
- Sonar S8264 en #1943 bloqueaba de verdad, porque la puerta incluye el job `sonar`. Arreglado en 48900920945: `actions: read` pasa al nivel de job en los 11 workflows con varios jobs, y el test comprueba el permiso efectivo de cada job. Pendiente de que la CI lo confirme.
- La rama `ci/deploy-indexnow-fuera` choca con #1943 en `deploy-pages.yml`. Tras fusionar #1943 hay que hacer rebase y dar `actions: read` al nivel de job del nuevo `indexnow`.
- Pendiente de decidir: el hook pre-push y avisar solo de los fallos.
- Medir en GSC el antes y el después sobre las 5.393 fichas afectadas, desde la fecha de fusión de #1942.
- P0 de GPT para la ficha: respuesta directa bajo el H1, FAQ visibles sin FAQPage y sin precio en el título.
- Carga nocturna: va en serie, sin atascos. 47965899740 está en el intake desde las 04:47 UTC; esperó a que terminara la anterior. Detrás hay 4 lotes en cola (47970051540, 47978071542, 47980041514 y 47986066497), así que no acabará antes de mediodía.
- Autores, primera búsqueda: «Preparando la búsqueda…» es el estado correcto mientras se hidrata. Lo tecleado se marca como `touched` y se aplica al terminar (reading-catalogue.js:661-711). Probablemente la batería mira antes de `data-catalogue-ready`. Fallo menor que queda: con hash en la URL, `restore()` se impone a lo tecleado.
- UX 24 frente a 96 (DECISIÓN DE DAVID): la página estática pinta 96 (`CATALOGUE_PAGE_SIZE`) y el JS hidratado pagina de 24 (`pageSize` y `slice(24)`). El arreglo estructural sería que el JS lea el tamaño de un atributo `data-` que emita la build. Falta elegir la cifra: 96 da coherencia y 24 aligera el móvil.
