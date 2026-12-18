# Recommendations browser QA: facetas y descubrimiento móvil (17/12/2026)

Parte de «dejar verde Recommendations browser QA en main» (ver `.ci/carga-2407-publicacion-2026-12-17.md`). Commerce y próximos van en otra tarea.

## 1. `qa/catalogue-facet-count-parity.mjs`: «5 frente a 5353»
- Causa: `Number.parseInt('5.353 libros', 10)` da 5 (el punto de millar es-ES corta el número). Solo aparece con facetas de más de 999 libros (`grupo=novela`: 5353).
- Arreglo: función común `contadorEs` en `qa/lib/numero-es.mjs` (punto, espacio duro o fino como millar) y uso en la prueba. Test: `qa/lib/numero-es.test.mjs` (`node --test`).
- Otros `qa/*.mjs` con el mismo patrón: ninguno más. Los demás que leen `[data-catalogue-count]` ya quitan el punto con `replace(/\./g,'')` (en la página, donde no se puede importar el módulo) y `atlas-catalogue-browser` lee `[data-atlas-count]`, que se escribe sin formato (`count.textContent = total`). No se han tocado.
- Antes (origin/main, servidor local): `grupo=novela: la etiqueta promete 5353 y el contador dice «5.353 libros»`. Después: `PASS catalogue-facet-count-parity (48 opciones)`.

## 2. `qa/catalogue-mobile-discovery.mjs`: «282 frente a 261»
- No crece con el catálogo ni es un número fijo: es la posición de la búsqueda antes/después de abrir Filtros (21 px).
- Causa medida: al abrir Filtros el panel es un `dialog` modal y `html:has(dialog:modal){overflow:hidden;scrollbar-gutter:stable}` (`assets/v1-base.css:63`) reserva 15 px de gutter. En el Chromium de escritorio de Playwright (barras ocultas) esos 15 px son fantasma: `main` pasa de 390 a 375 px, y la cabecera del catálogo (título 87 + hueco 12 + atajos 237 = 336 px) deja de caber en 335 y se parte en dos líneas (+21 px). En un contexto móvil real (`isMobile` + `hasTouch`, barras superpuestas) no hay gutter: 261 → 261.
- Es defecto de la prueba (mide «móvil» con un contexto de escritorio), no de la página; en teléfonos reales y en escritorio con barras clásicas el gutter ya estaba ocupado y no hay salto.
- Arreglo: la prueba abre cada anchura con `isMobile: true, hasTouch: true`.
- Antes: `AssertionError: abrir Filtros desplaza la búsqueda` (282 frente a 261). Después: `PASS catalogue mobile discovery` (320, 390 y 768 px).
- Pendiente de diseño (no tocado): la cabecera del catálogo a 390 px solo tiene 14 px de holgura. Si se añade otro atajo, se parte en dos líneas aunque no haya gutter.

## Verificaciones locales (servidor `qa_static_server.py` en 4311, sitio construido con `build-reading-catalogue.py`)
- `node --test qa/lib/numero-es.test.mjs`: 3/3.
- Las dos pruebas de navegador, rojas en origin/main y verdes con el arreglo (arriba).
- Puerta local y estado de CI: ver el resumen final de la tarea / la PR.

## Pendiente
- Ver en CI de la PR que «Recommendations browser QA» pasa estos dos pasos; commerce y próximos son de otra tarea.

## Procesos
Servidor de 4311 cerrado; sin navegadores abiertos.

## Merge con main (17/12)
- #2412 creó qa/lib/numero-es.mjs (enteroEs) a la vez que #2420 (contadorEs): conflicto add/add. Resuelto con la versión de main; qa/catalogue-facet-count-parity.mjs usa enteroEs (lanza error en vez de NaN si no hay número). catalogue-mobile-discovery.mjs no importaba el módulo.
- Clase de fallo: dos trabajadores crearon el mismo helper en paralelo. Arreglo: antes de crear qa/lib/* o scripts/lib/* buscar en main y en gh pr list. Fila pendiente (scripts/pendientes_indice.py no existe en main): --nuevo actions --pr 2420.

