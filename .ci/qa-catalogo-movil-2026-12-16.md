# QA en vivo del catálogo móvil (16/12/2026)

Producción `https://davidportodiaz.com/recomendaciones/`, Playwright (Python) con Chromium, 390×844, `has_touch` + `is_mobile`,
user agent de Chrome móvil real (Cloudflare da 403 al de por defecto), toques reales (`tap`), ejecuciones completas
de 2 minutos. Cuento recargas con un marcador en `window` (desaparece si la página se recarga) y el evento `load`;
recojo `console.error/warning`, `pageerror` y peticiones de navegación. El script vive fuera del repo (no se versiona).

## Resultado

| Caso | Resultado |
|---|---|
| Cabecera en una línea (55 px, sin scroll horizontal) | OK |
| Abrir «Filtrar» con un toque (carga el índice al primer toque) | OK, 2-4 s |
| Marcar tipo / género / formato / precio 5-30 / páginas / fechas | OK |
| «Ver N libros» sube a resultados (cabecera de resultados a 66 px) y cierra, sin recarga; el recuento coincide con el botón (37) | OK |
| Quitar filtros uno a uno con las chips (8 chips: 37 → 40 → 161 → 176 → 566 → 1.430 → 20.015 → 24.338) | OK, sin recarga |
| Restablecer (hash limpio, recuento base) | OK |
| **«Aplicar filtros» (botón del pie del panel)** | **FALLO real, arreglado** |
| Ordenar (hoja móvil, elegir «Más antiguos»: cierra, aplica, sube a resultados) | OK |
| Paginar: Siguiente, número, Anterior, «Ir a la página 7» | OK, sin recarga (0,4-1,9 s) |
| Buscar por título, autor e ISBN (1, 1 y 1 resultado) | OK |
| «Todos los géneros»: abrir, buscar «fant», cerrar, reabrir, elegir | OK; elegir navega a `/generos/infantil/` (0,9-3 s), esperado |
| Compartir (sin `navigator.share` en Chromium: copia el enlace y muestra «Enlace copiado») | OK |
| Errores de consola / `pageerror` / peticiones fallidas | 0 |
| Recargas inesperadas | 0 (las únicas navegaciones son el género elegido y la vuelta al catálogo) |
| Bloqueos | Ninguno; un `evaluate` tras todo el recorrido responde en ~200 ms |

## Fallo real: «Aplicar filtros» no hace nada visible en móvil

- **Síntoma:** en el panel móvil (un `<dialog>` modal) hay dos botones de aplicar: «Ver N libros» arriba, que cierra el
  panel y sube a los resultados, y «Aplicar filtros» al pie, que es el `submit` del formulario. Tocar este último dejaba el
  panel abierto, sin subir a los resultados (la cabecera de resultados seguía a 503 px bajo el panel). Los filtros ya se
  aplicaban en vivo, así que para quien lo toca parece que el botón no funciona.
- **Causa raíz:** solo `[data-catalogue-apply]` tenía el manejador de «cerrar y subir» (`assets/reading-catalogue.js`, primer
  bloque, ~l. 66). El `submit` del formulario solo ejecutaba `apply()` (filtrar) y no cerraba nada.
- **Arreglo de método:** la acción «cerrar el panel y dejar los resultados a la vista» pasa a una función (`showResults`)
  que usan los dos caminos; el `submit` la llama solo si `matchMedia('(max-width:900px)')` coincide (en escritorio el panel
  no es un diálogo y no cambia nada). No se toca el bloque del buscador (PR #2383 toca otras líneas: ≥206).
- **Test:** `qa/catalogue-mobile-discovery.mjs` (390 px) amplía el recorrido: marcar un tipo, tocar «Aplicar filtros» y exigir
  que el panel se cierre, `aria-expanded="false"`, la cabecera de resultados quede en `(-60, 220)` px y no haya recarga.
- **Comprobado en vivo con el JS corregido** (la producción sirve el JS parcheado mediante `route.fulfill` de Playwright, no
  desplegado): panel cerrado, cabecera de resultados a 66 px, 0 recargas, «Ver N libros» sigue igual. Sin el arreglo, la misma
  prueba da panel abierto y cabecera a 503 px.
- **Bump de asset:** no se sube. Desde ADR 0006 fase 2 el `?v=` está congelado en `TRACKED_ASSETS` (`reading-catalogue.js`: 96)
  y el publicado es la huella del contenido; `--update-hashes` ya no hace nada y subirlo a mano solo provoca conflictos
  con #2383, que lo lleva a 97.

## Observaciones sin tocar (no son fallo de este caso)

- **Recuento 26.125 → 24.338 al cargar el índice.** La página estática dice «26.125 libros»; al tocar «Filtrar» (carga el
  índice) el recuento pasa a 24.338 porque el estado por defecto es «Ya publicados». Es coherente con el selector de estado
  pero el primer número cambia sin que el usuario haya filtrado. Decisión de producto, no se toca.
- **Ventana del boletín («reading-channels-popup»)** es un `<dialog>` modal que aparece a mitad del recorrido (por scroll o
  tiempo) y tapa los toques hasta cerrarlo. Tiene «Cerrar» y «Ahora no»; el script lo cierra como lo haría una persona.
  No es del catálogo y su diseño lo decidió David.
- **Primera búsqueda lenta:** 5-9 s por búsqueda en el script (≈4 s son esperas fijas del script) y 17 s en una ejecución
  suelta. Es el problema que ya cubre #2383 (buscador sin DOM de 26.125 tarjetas); no se duplica.
- «Siguiente» tarda 1,9 s la primera vez y 0,4-0,9 s después.
- Estética: nada que anotar.

## Verificaciones del arreglo

- `pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_reading_catalogue_approved_design.py tests/test_versiones_sin_choque.py`: 50 passed.
- `node --check` de `assets/reading-catalogue.js` y `qa/catalogue-mobile-discovery.mjs`: sin errores.

## Pendiente

- El QA `catalogue-mobile-discovery.mjs` ampliado no se ha podido ejecutar en local (el worktree ligero no tiene `recomendaciones/` ni el
  índice generado); lo ejecutará la CI de la PR. La verificación local fue la de producción con el JS parcheado.
- CI de la PR y fusión (auto-merge `--squash`) a cargo del jefe.
- Repetir este recorrido en vivo tras el despliegue para confirmar el arreglo en producción.
