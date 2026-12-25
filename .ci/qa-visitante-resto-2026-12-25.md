# QA como visitante: web fuera del catálogo (25/12/2026)

Alcance: 59 URL del sitemap-paginas (sin /recomendaciones) + /privacidad + una 404, contra producción. Playwright en
Chromium, Firefox y WebKit (uno cada vez), 360/820/1440 px y 1440 a zoom 200 % (720 px a escala 2). Nada enviado:
los POST/PUT se abortaron y no se inició sesión en nada.

## Comprobado
- Carga, consola, respuestas >=400, imágenes rotas, desborde horizontal, h1 único, foco visible en 12 tabulaciones:
  Chromium, Firefox y WebKit en 4 tamaños. Sin errores de consola ni desbordes ni textos cortados detectados.
- 96 enlaces internos de esas páginas (sin fichas de catálogo): todos 200. La 404 devuelve 404.
- Menús (aria-expanded + panel visible + Escape), acordeones, vídeo de portada (carga y se reproduce), descarga
  `a[download]` (200), buscador del atlas (praga=4, basura=0), popup de boletín (abre, foco dentro, trampa de Tab,
  Escape cierra, vacío/ inválido muestran «Introduce un email válido» sin enviar).
- Interacciones completas: Chromium 360/820/1440; Firefox 360 y 1440 (herramientas sin pulsar imprimir/descargar);
  WebKit 360.

## Fallo real arreglado (esta PR)
- Menú de cabecera (`.masthead-nav__submenu-trigger`): abierto con ratón en Safari, Escape no lo cierra. Causa: Safari
  no da foco al botón al hacer clic y el cierre escucha `keydown` en el `<li>`. Arreglo: `trigger.focus()` al abrir
  (assets/v1-shell.js). Pruebas: tests/test_submenu_foco_clic.py (estática, entra en CI) y
  tests/mejoras-web/mw-0084-escape-safari.mjs (WebKit real; falla sin el arreglo y pasa con él, lanzada a mano:
  la PR NO depende de ella).

## Para David (diseño/gusto o decisión, no tocado)
- /autor y el medallón de /libros/samuel-entre-mundos/ usan `<img>` AVIF sin alternativa: el WebKit de Playwright en
  Windows no decodifica AVIF (limitación de la herramienta, no se pudo ver en Safari real); Safari <16.4 no las vería.
- Tras cerrar el popup de boletín con Escape el foco queda en `body` (no vuelve al elemento previo).
- Pie: los grupos (OBRA, LEER…) no se pliegan a >=820 px (siempre abiertos); a 360 sí. Parece intencionado.
- Rutas que no existen (404): /blog, /servicios, /concursos, /calendario, /boletin, /donaciones, /enlaces. Los
  equivalentes son /cuaderno/, /convocatorias-escritores/, /eventos y /ferias, /apoyar/. Por si alguien las enlaza fuera.
- La portada tiene una intro animada que intercepta clics unos segundos (diseño).

## Pendiente / no comprobado
- Interacciones en Firefox 820, WebKit 820 y 1440; zoom 200 % solo carga/desborde, no interacciones.
- Botones imprimir/descargar de herramientas (en Firefox un clic previo colgó la navegación del test; no reproducido
  en carga limpia, así que se achaca a `print()` en headless, sin confirmar).
- Enlaces externos y envío real de formularios (por norma).
- puerta_previa.py: 94 contratos afectados, 82 delegados a Actions; un contrato local cae por requerir materializar
  el catálogo entero (no se ejecuta en local por norma). Los 4 tests rápidos + el nuevo: 63 pasan.
