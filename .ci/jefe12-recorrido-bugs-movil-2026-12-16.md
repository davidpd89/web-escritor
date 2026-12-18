# jefe12 · Recorrido de bugs móvil (16/12/2026)

Rama `jefe12/recorrido-bugs-movil`. Sin secretos.

## Qué hay
`qa/recorrido-bugs-movil.mjs [publicada|local] [informe.json]` (Playwright, Pixel 7 e iPhone 13 por nombre, base por nombre, exit 1 si hay hallazgos).
Reutiliza lo existente (no duplica): `catalogue-mobile-filter-stress` (fuzz), `recorrido-movil-tactil` (medidas de tamaño/desborde), `consola-red-recorrido` (consola/red masiva), SEO de #2333.
Cubre con invariantes de estado (no capturas): pestañas al primer toque (+latencia), vista activa ⇔ hash, recuento ⇔ tarjetas, hoja de género con teclado simulado (setViewportSize), género → página → Atrás, buscador (con y sin resultados), orden (hoja), paginación y Atrás, ficha en pestaña nueva y en la misma + Atrás (bfcache), cajas de precio (formato, tag davidporto-21, sponsored, noopener), compartir (navigator.share), enlaces autor/editorial de una ficha (<400), casillas de filtro (marcar/desmarcar/recuento), consola, 4xx/5xx, CLS (>0,1 carga, >0,25 sesión), scroll horizontal.
Falsos positivos evitados: `<details>`/modal no visibles se tratan con el panel abierto; `target=_blank` de «Ficha» no es fallo de navegación; goatcounter 429 ignorado; el catálogo completo se hidrata tras el primer gesto (se espera a que pestaña y recuento se asienten antes de afirmar).

## Resultado en la publicada (comprobado, 4 pasadas)
| Bug | Reproducción | Gravedad |
|---|---|---|
| Pestañas Novedades/Todos/Próximos tardan 4-6 s en activarse tras el primer toque («Preparando la búsqueda…», sigue marcada «Ya publicados») | `/recomendaciones/`, tocar la pestaña sin esperar, ambos móviles | baja-media (funciona, sin feedback) |

Descartado: «2 de 8 casillas sin cambiar» (samuel94) no es bug: 8/8 de «grupo» se marcan, cambian el recuento y revierten con toque; 0 de 48 deshabilitadas; era `check()` de Playwright sobre casilla oculta tras la etiqueta.
Sin hallazgos: consola, 4xx/5xx, tag de afiliado, compartir, enlaces autor/editorial, orden, paginación, CLS, desborde.
Los 3 bugs conocidos (chip pegado tras Atrás, hoja bajo teclado, Próximos al primer toque) **no se reproducen hoy en la publicada** con este recorrido (Próximos activa en ~1,5 s). No he podido comprobar que el recorrido se ponga rojo con la build antigua.

## Programación
`scripts/install-recorrido-bugs-movil-task.ps1` registra la tarea local diaria 07:20 `WEB_Recorrido_Bugs_Movil` (log en `%LOCALAPPDATA%\web-escritor`). **No registrada aún**: requiere la PR fusionada y el checkout principal al día.
Para jefe07 (workflow, no tocado): job `schedule` diario con `npm ci`, `npx playwright install chromium` y `node qa/recorrido-bugs-movil.mjs publicada recorrido.json`, subir `qa-artifacts/` y avisar solo si falla.

## Pendiente
Registrar la tarea tras fusionar; probar el recorrido contra una build previa a jefe09; modo `local` necesita servidor en 127.0.0.1:4173 y `recomendaciones/` en disco; ampliar a scroll infinito si existe (no lo hay: paginación por enlaces) y a más fichas.
Prompt: «Repo web-escritor, tras fusionar jefe12/recorrido-bugs-movil: registrar scripts/install-recorrido-bugs-movil-task.ps1 y revisar el primer log.»
