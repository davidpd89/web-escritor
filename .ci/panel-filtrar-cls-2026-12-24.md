# Panel «Filtrar» en el móvil: alto fijo (24/12/2026)

Rama `fix/panel-filtrar-cls`. Fila: `.ci/pendientes/rendimiento-movil/2026-12-24-cls-0-46-0-65-en-el-panel-filtrar-al-cam.md` (sigue abierta, ver «Pendiente»).

## Cambio (aprobado por David el 24/12)

- `assets/reading-catalogue.css`, solo en `@media(max-width:900px)`: `dialog#catalogue-refine` sigue pegado abajo y ahora
  con `height:86vh; height:86dvh` (además del `max-height` que ya tenía). Los filtros se desplazan dentro
  (`overflow:auto`, `overscroll-behavior:contain`). Zona segura: abajo ya estaba; se añade izquierda/derecha
  (`max(1rem, env(safe-area-inset-left/right))`) para el apaisado con muesca. Escritorio, colores, orden y textos, sin cambios.
- `qa/panel-filtrar-cls.mjs` (nuevo): mide en Pixel 7, iPhone 13, 320 px y apaisado el CLS (peor ventana) al cambiar
  desde/hasta y páginas=muy-larga, separando el del propio panel, el de dentro del panel y el total. Comprueba además
  alto constante y pegado abajo, desborde, foco dentro al abrir, Escape, teclado (viewport al 55 %: campo activo y
  «Ver N libros» visibles, «Limpiar» alcanzable desplazando) y texto al 200 %.
  `QA_CSS=ruta.css` sirve otra hoja sobre la web publicada; `QA_ESTRICTO=1` hace fallar también el CLS interno.
- `tests/test_panel_filtrar_alto_fijo.py` (nuevo): contrato sin navegador (height con vh de reserva y dvh, pegado abajo,
  overflow, safe-area). Comprobado que falla quitando el `height`.

## Medidas (web publicada, CSS de main frente al CSS nuevo, mismo guion)

| Perfil | Alto del panel antes | Después | CLS del panel antes | Después | CLS dentro del panel antes | Después | CLS total antes | Después |
|---|---|---|---|---|---|---|---|---|
| Pixel 7 | 522-722 px (varía 200) | 722 fijo | 0,193 | **0,000** | 0,026 | 0,181 | 0,293 | 0,181 |
| iPhone 13 | 522-571 px (varía 49) | 571 fijo | 0,243 | **0,000** | 0,045 | 0,216 | 0,518 | 0,216 |
| 320×568 | 488 (ya al máximo) | 488 fijo | 0,000 | 0,000 | 0,228 | 0,268 | 0,228 | 0,268 |
| Apaisado (Pixel 7) | 310 (ya al máximo) | 310 fijo | 0,000 | 0,000 | 0,266 | 0,140 | 0,266 | 0,140 |

Pasos: abrir Filtrar, abrir Fechas y Páginas, `desde=2026-12-24`, vaciar, `hasta=1926-10-01`, vaciar,
`paginas=muy-larga`, vaciar (eventos `change` sintéticos, como el selector nativo del móvil). Varía ±0,05 entre pasadas.
Después: 0 fallos en desborde, foco, Escape, teclado y texto al 200 % en los cuatro perfiles.

Capturas (`.ci/capturas/panel-filtrar-cls-2026-12-24/`): `antes-*-abierto.png` (el panel abre a 522 px y crece al filtrar)
frente a `despues-*-abierto.png` (abre ya a su alto fijo); `despues-iPhone-13-teclado.png`; `despues-320-texto-200.png`.

## Pendiente (decisión de diseño, consultar a David)

El CLS total no baja de 0,1: queda un salto **dentro** del panel. Al poner `hasta=1926-10-01` el JS oculta los grupos
que se quedan sin libros (Tipo, Género, Subgénero, Edición) y el bloque Páginas/Fechas sube 188 px en el iPhone 13
(0,13-0,21 según el perfil). No es el alto del panel, por eso la fila sigue abierta con nota. Opciones: dejar los
grupos vacíos en su sitio desactivados (con «0»), o reservar su hueco. El QA lo avisa y con `QA_ESTRICTO=1` lo
cuenta como fallo.

## Verificación local

- `python -m pytest` del contrato nuevo, `test_catalogo_movil_tactil_hover_teclado.py` y la puerta rápida de la norma: 61 pasados.
- `node qa/panel-filtrar-cls.mjs publicada` con `QA_CSS` = CSS de main (4 fallos: alto que cambia y CLS del panel) y con el
  CSS nuevo (0 fallos, avisos del CLS interno).
- Sin navegadores abiertos al acabar (Playwright headless, cerrado en `finally`).
