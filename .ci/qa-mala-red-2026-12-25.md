# QA en condiciones malas (web publicada) — 25/12/2026

Playwright (Chromium, un solo navegador a la vez, cerrado al acabar) sobre https://davidportodiaz.com. Viewports 360x740 y 390x844.

## Comprobado (sin fallo)
- Carga y desbordes horizontales (/, /recomendaciones/, con filtros, /libros/, /offline.html): 0 px de desborde, sin errores de consola.
- 3G lenta (50 KB/s, 400 ms): DCL en ~10 s con texto ya visible; corte de red a mitad: el listado (48 tarjetas) sigue en pantalla y al volver la red se recupera.
- Volver desde una página enlazada (autor) al catálogo con `#grande=novela&tipo=fantasia&pagina=2` y desde `#q=dragon`: conserva filtros y página. Recargar y pestaña nueva con el filtro en la dirección: igual.
- Sin JavaScript: 48 tarjetas, paginador estático, 0 desborde (el hash de filtros no se aplica sin JS: esperado, hay enlaces a categoría/autor).
- Almacenamiento bloqueado (localStorage/sessionStorage lanzan SecurityError): catálogo y filtros funcionan (el error `register` de mi prueba fue artefacto: simulé `serviceWorker` undefined con la clave presente; el código usa `"serviceWorker" in navigator`).
- App instalada sin conexión: `/` desde caché; páginas no visitadas → offline.html correcto.
- Movimiento reducido: sin animaciones infinitas, sin scroll suave.

## Fallo real arreglado
**Atrás desde una ficha caía lejos de la tarjeta.** Pasos: móvil 360, abrir `/recomendaciones/#grande=novela&tipo=fantasia&pagina=2`, bajar a la tarjeta 20, tocar el autor, Atrás. El scroll pasaba de 18271 a 19498 px (al pie): `content-visibility:auto` con `contain-intrinsic-size:auto 700px` estimaba 700 px y las tarjetas reales miden 815–1050 px (360–1280 px), así que el listado crecía ~3000 px al pintarse y el navegador restauraba sobre una página más corta.
Arreglo en origen (clase entera: tarjeta de libro): 840 px base y 1000 px desde 768 px (`assets/reading-catalogue.css`), con contrato `tests/test_t30_alto_estimado_tarjeta.py`.

## Lista de gusto (no tocada)
- Modo oscuro del sistema: la web sigue en claro (fondo blanco con `prefers-color-scheme: dark`). Decisión de diseño.
- El aviso de boletín se abre al bajar mucho en el catálogo y tapa tarjetas hasta cerrarlo.

## Pendiente / no comprobado
- No he verificado en producción el arreglo (se publica tras la fusión): repetir `d.cjs`-style (scroll antes/después de Atrás, tolerancia ~1 pantalla).
- `puerta_previa.py` superó 10 min en local y se detuvo: la cubre Actions. `test_builders_versiones_vigentes` y `test_reading_catalogue_font_subset` no se ejecutaron en local (pesados).
- 390x844 solo en carga/desbordes; atrás/adelante y 3G solo en 360x740.
- Tarjetas de /recomendaciones/autores/ (`contain-intrinsic-size:auto 340px`) sin medir.
