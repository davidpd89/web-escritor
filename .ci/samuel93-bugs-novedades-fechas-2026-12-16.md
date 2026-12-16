# samuel93 · Novedades y fechas de publicación (16/12/2026)

«Hoy» = 2026-12-16 en hora de Madrid. Web publicada (https://davidportodiaz.com) cruzada con `data/reading-catalogue/libros/*.json`
(26 213 libros; el fichero único `reading-catalogue.json` ya no existe).

## Fallos

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| El asistente del catálogo («¿Buscas algo recién publicado?» → «Sí, de los últimos 30 días») pide una ventana de 31 días entre las 00:00 y las 02:00 de Madrid | Reloj en 2026-12-16T23:30Z (17/12 00:30 Madrid): `desde` salía 2026-11-16 en vez de 2026-11-17 | `assets/reading-catalogue.js` calculaba el día con `new Date(Date.now()-30d).toISOString()` (UTC); el resto del fichero usa `today()` de Madrid. Clase: día civil derivado del reloj UTC | Nuevo `daysAgo(n)` basado en `today()` (Madrid); `reading-catalogue.js?v=95` con `bump-asset-version.py` | `tests/test-novedades-ultimos-30-dias.mjs` (falla antes: no existe `daysAgo` y sigue el patrón UTC) |

## Comprobado sin fallos (publicada, `qa/novedades-fechas-recorrido.mjs publicada`)
- Vistas Novedades (7 días), Próximos, Publicados y Todos: pertenencia, orden (página 1, 2, 3, mitad, penúltima y última), fecha de cada tarjeta = datos, cinta «Novedad»/«Próximamente» correcta, sin libros sin fecha entre los fechados, ninguna lista vacía sin mensaje (vista × 36 géneros).
- Reloj simulado en el cambio de día de Madrid (22:30Z, 23:30Z con zona Nueva York, 00:30Z con zona Tokio): vistas y cintas correctas.
- 58 fichas (novedad, próximas, lejanas, clásicos, sin portada, sin precio, sin fecha): fecha, `<time>`, cinta y textos «próximamente/preventa/ya disponible» coherentes; 0 errores 4xx/5xx de consola ni red.
- Estático (script puntual, no guardado): RSS `novedades.xml`, `proximos-lanzamientos.ics` (1 840 eventos), 35 hubs de género (Novedades / Próximos), «Novedades de la semana» (recuentos por día y por semana exactos) y 114 cabeceras «Última publicación / Próximo» de autores y sellos: todo coincide con los datos.
- Borradores (88): 404 correcto; los 24 sin fecha exacta salen al final de «Publicados».
- Cinta ausente unos 400 ms al paginar: son tarjetas en carga diferida (esqueleto), no un fallo.

## Sin arreglar / pendientes
- Orden de «Todos»: del más lejano al más reciente (futuro primero). Es el diseño actual; no se cambia sin decisión de David.
- Entorno: el worktree ligero no tiene `recomendaciones/` ni `materializar_generados`, por lo que `check-asset-versions.py` y la colección de tests de sitemaps no se pudieron ejecutar localmente; sí `bump-asset-version.py` y los tests listados.
- Posible conflicto de `?v=` con la PR #2338 (también toca el JS del catálogo): si choca, resolver al rebasar con otro bump.

Verificaciones locales: pytest de reparar_en_origen, check_reading_data_cobertura y gh_listas (37 pasan); `node --test tests/test-novedades-ultimos-30-dias.mjs` pasa.
