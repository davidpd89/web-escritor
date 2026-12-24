# Accesibilidad de uso real: teclado, lector de pantalla y preferencias (24/12/2026)

Web probada: https://davidportodiaz.com (publicada, un solo Chromium oculto de Playwright, una pestaña cada vez, cerrado al acabar).

## Qué se probó
- Páginas (una por plantilla): portada `/`, catálogo `/recomendaciones/`, ficha `/recomendaciones/libros/a-266-1-narrativa-9791370182687/`, autor `/recomendaciones/autores/ben-tarnoff/`, editorial `/recomendaciones/editoriales/a-buen-paso-editorial/`, categoría `/recomendaciones/categorias/cocina/`, saga `/recomendaciones/sagas/diario-de-greg/`, cuaderno `/cuaderno/que-es-el-portal-fantasy/`, herramienta `/herramientas/contador-palabras/`, asistente `/asistente/`, legal `/aviso-legal`.
- Formatos: móvil 320, 360 y 390 (táctil), tableta 768 y 1024 (táctil), portátil 1366, escritorio 1920 y 390 con texto al 200 %.
- Por página y formato: axe-core (wcag2a/aa, 2.1, 2.2 AA y buenas prácticas), `lang`, un solo h1 y saltos de encabezado, desborde horizontal, 70 pulsaciones de Tab (foco con anillo, foco en elemento sin tamaño, repetición = trampa), apertura de desplegables y Escape, movimiento reducido (animaciones largas o infinitas), contraste alto (`forced-colors`: controles sin borde), espaciado ampliado WCAG 1.4.12 (línea 1,5, letras 0,12 em, palabras 0,16 em, párrafos 2 em) y texto al 200 %.
- No se envió ningún formulario ni se inició sesión en nada.

## Sin fallos
`lang="es"`, un h1 y encabezados sin saltos en las 11 plantillas; sin desborde horizontal en ningún formato; sin trampas de foco (las 4 alertas del script eran enlaces con el mismo nombre, no trampas); el foco de las tarjetas se dibuja en el `::after` que estira el enlace (el script lo marcó como «sin anillo» por error); con movimiento reducido no queda ninguna animación larga o infinita; con contraste alto ningún control pierde su borde; portada, ficha, cuaderno, herramienta, asistente y legal pasan axe sin violaciones a 390 px y con texto al 200 %. `<summary>` no se cierra con Escape (es un `<details>` nativo, no un menú emergente): no es fallo.

## Fallos reales y arreglo (una PR, en origen)
1. **WCAG 2.5.3 (nombre ≠ texto visible)** — axe `label-content-name-mismatch`, 48 enlaces en el catálogo, 46 en categorías, 9 en sagas.
   - Botón «Tapa dura en Amazon ↗» con `aria-label` «Comprar «X» en Amazon · Tapa dura»: quien dicta «clic en Tapa dura en Amazon» no acertaba. Ahora el nombre empieza por el texto visible: «Tapa dura en Amazon: «X» (otra pestaña)». Igual con «Ver en Amazon» (próximamente). `scripts/build-reading-catalogue.py` (`list_book`).
   - Portada de la tarjeta: su texto visible son las cintas («Más vendido», «Novedad», «Edición limitada») y el nombre no las decía. `syncCoverNames` en `assets/reading-catalogue.js` las antepone al nombre cada vez que `renderNovelty` cambia la cinta del día; el build separa las cintas con un espacio (`cover_badges`) para que el texto visible sea «Más vendido Novedad» y no «Más vendidoNovedad».
2. **WCAG 2.5.8 (zona táctil 24 px)** — axe `target-size`:
   - Autor en la tarjeta (catálogo y ficha de editorial): el enlace en línea quedaba recortado a ~20 px por `overflow:hidden` de la línea. Ahora `inline-block` (26 px) en `assets/reading-catalogue.css`.
   - Migas de pan (`Inicio`) en móvil: al partirse en filas, los enlaces de 25 px se pisaban (filas a 22 px). `row-gap` de .35rem a .6rem en `assets/v1-components.css`.
3. **WCAG 1.4.12 (espaciado)**: la fecha y la valoración de la tarjeta tenían `height` fijo con `overflow:hidden`, por lo que con interlineado 1,5 se cortaban 4 px de letra. Pasan a `min-height` (igual aspecto por defecto).

Prueba que lo cubre: `tests/test_accesibilidad_uso_real.py` (7 casos) y ajustada `tests/test_listas_amazon.py`.

## Comprobado
- `pytest` de los 4 contratos «antes de cada push» + `test_accesibilidad_uso_real.py`, `test_listas_amazon.py`, `test_portadas_formato.py`, `test_indices_componente_comun.py`, `test_catalogo_accesibilidad_tarjetas.py`: verde en local.
- Verificación sobre la web publicada inyectando CSS/JS de la PR y repitiendo axe: `label-content-name-mismatch` 48 → 0 (catálogo 390 y 1366), `target-size` de autores y migas → 0 (categoría 320 queda en 0 violaciones).
- `puerta_previa.py` lista 397 contratos: no se corre en local, la cubre Actions.

## Queda (no se toca) — «Para David»
- Las pastillas redondas de 36–44 px (paginación `Página 2`, `Siguiente`, «Audible Prueba gratis», «Sus libros en Amazon») salen en axe `target-size` como «parcialmente tapadas»: es un falso positivo porque el borde redondeado deja las esquinas del rectángulo sin zona de pulsación; miden más de 24 px. Sin cambio.
- Con espaciado ampliado, título (2 líneas), descripción (6 líneas) y etiquetas (una fila) de la tarjeta siguen truncándose por diseño (`line-clamp`/`overflow:hidden`); el texto completo está en la ficha. Es decisión de diseño de tarjetas con filas calculadas; captura: `.ci/capturas-a11y-espaciado-tarjeta-2026-12-24.png`.
- El botón flotante de Telegram queda fuera de los puntos de referencia (axe `region`, buena práctica, impacto moderado) en catálogo, autor, editorial, categoría y saga. Meterlo en un `<aside>` o `<nav>` es un cambio de estructura que no pidió nadie; apuntado.
- Portada a 1366 con espaciado ampliado: `.intro` 1280/768 recortado (animación de entrada a pantalla completa); diseño, sin tocar.
- No se probaron lectores de pantalla reales (NVDA/VoiceOver): solo el árbol de accesibilidad vía axe.
