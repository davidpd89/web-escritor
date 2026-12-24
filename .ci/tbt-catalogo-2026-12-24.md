# TBT del catálogo y Kindle en móvil (24/12/2026)

Sigue a `.ci/velocidad-web-2026-12-24.md` (TBT móvil ~1 s en catálogo y Kindle).

## Causa
Una sola tarea larga: la evaluación inicial de `assets/reading-catalogue.js` (0,5-1,3 s con CPU x4). Perfil de CPU
(Playwright oculto, Chromium, un navegador, service worker bloqueado, caché desactivada, Moto G Power, 4G lenta, CPU x4):
crear las 1.572 casillas de rutas de Amazon (~300 ms), la primera maquetación forzada en `fitGrandRow` (~200 ms; es la
maquetación inicial de una página de 9.400 nodos, no un bucle caro: cada relayout posterior cuesta ~3 ms), crear
`Intl.DateTimeFormat` con zona horaria (~85 ms) y el resto del arranque, todo hasta el primer `await`.

## Cambio
`ceder()` (setTimeout 0) en tres puntos de la función de arranque (ya `async`): antes de crear las casillas, antes
de `boxes` y antes de los oyentes de la fila de grupos. Después de registrar `pageshow` y `readingOffers.onChange`,
si la página ya cargó o las ofertas ya respondieron mientras cedía, se aplica `refresh()`/`renderMarket()` como antes.
No cambia ni el aspecto ni el comportamiento.

## Medida (mediana de 3, TBT móvil ms)
Comparación entre iguales: el JS servido por intercepción en la página publicada (HTML real), `origin/main` contra el cambio.

| Página | Antes | Después |
|---|---|---|
| Catálogo `/recomendaciones/` | 425 (400, 425, 540) | 215 (37, 215, 229) |
| Kindle `/recomendaciones/kindle/` | 332 (31, 332, 464) | 208 (193, 208, 298) |

Publicado tal cual (JS por red, sin intercepción): catálogo 678, Kindle 705; la tarea mayor pasa de 480-1.340 ms a
~200-330 ms. FCP sin cambio (1,7-2,6 s en ambos). Ojo: la web se desplegó (#2943) durante la medida; las cifras de
arriba son todas con la versión nueva.

## Verificado
- DOM final del catálogo idéntico (md5 de `[data-reading-catalogue]`) con y sin el cambio en `/recomendaciones/`,
  `/kindle/` y `#grande=novela`; 1.572 casillas, mismos chips ocultos, mismo recuento, 0 errores de página.
- `node --check`, pruebas rápidas de la norma y `puerta_previa.py` (ver la PR).
- Navegadores cerrados (un Chromium por script, `browser.close()` en `finally`).

## Pendiente
- QA tras el despliegue: repetir la medida en vivo (3 pasadas) cuando el cambio esté publicado.
- No se tocó: crear las casillas solo al abrir el filtro (bajaría más, pero cambia cuándo existen; no compensa ahora).
