# Un solo azul, un solo estilo de título y Telegram en círculo (23/12/2026)

Tarea: diseño aprobado por David el 23/12 (maqueta https://claude.ai/artifact/QLJgxaN7Kc1sL4Z9dYUA4g, secciones 2-4).
Rama `agent/azul-titulos-telegram`, worktree `.worktrees/azul-titulos` desde origin/main `daeb98a5`.
La maqueta no se pudo abrir desde la sesión (artefacto no compartido con el conector); se siguió el texto de la tarea.

## Cambios

1. **Un solo azul** (`--color-accent: #1d4f96`, 8,0:1 sobre blanco, AA y AAA; era ya el más usado: 154 usos).
   - 378 literales azules en 47 hojas sustituidos por `var(--color-accent)`; transparencias con
     `color-mix(in srgb,var(--color-accent) N%,transparent)`. Retirados #0d2c57, #0a4d9f, #0075b8, #0072b3, #136b94,
     #017db8, #2481cc, #254f60, #10294f, #0b2a3d, #1e40af, #2563eb… y cada `--familia-blue(-deep)` apunta al token.
   - `--color-accent-hover` y `--color-accent-strong` = `var(--color-accent)` (hover del mismo azul).
   - Marcas: `--marca-telegram` (#229ed9) y `--marca-discord` (#5865f2), solo para iconos; los botones con texto de
     Telegram usan el azul único.
   - Quitadas dos redefiniciones locales en v1-home.css y v1-samuel.css (habrían quedado cíclicas).
   - `lecturas/` (carga styles.css sin tokens) enlaza ahora `v1-tokens.css`. `offline.html` (autónoma) usa
     `color-mix` sobre su propia `--accent` y se recalculó su hash CSP de estilo.
   - Excepción documentada: /redes-sociales/ conserva el color de marca de cada red (Facebook, Bluesky…).
2. **Un solo estilo de título**: regla única al final de `v1-shell.css` (hoja común de todas las páginas v1, también
   las generadas): h1 Manrope 800, `--titulo-h1` (clamp 1,85-2,75rem), azul único. h2 (Manrope 800, `--titulo-h2`) y
   h3 (Manrope 700, `--titulo-h3`) de sección en `main`, sin tocar títulos de tarjeta/tesela (las tarjetas del catálogo
   son de p81), etiquetas en versalitas ni `.sr-only`. `v1-fonts.css` declara Manrope hasta 800 (el fichero variable ya
   tenía el eje 200-800; con `400 700` el 800 se pintaba a 700).
3. **Telegram, opción B**: círculo de 48 px con el icono, esquina inferior derecha, azul único, sin desplegarse en
   pastilla. Ahora también en el catálogo; en móvil sube por encima de «Ordenar · Filtrar» y se oculta con el panel de
   filtros abierto. Sigue oculto en móvil donde la página ya ofrece Telegram en el contenido (ficha).
4. **Contratos**: `tests/test_un_solo_azul.py` (sin azules sueltos en CSS ni estilos en línea, token AA, sin ciclos),
   `tests/test_titulos_un_solo_h1.py` (exactamente un h1 por página del árbol publicado, versionado + generado; regla
   única Manrope 800; escala decreciente; ninguna otra hoja fija el h1 con !important), `tests/test_telegram_fab.py`
   actualizado (círculo, sin etiqueta, no tapa filtros). QA de navegador: constantes de azul de 9 scripts
   (`qa/*-design-browser.mjs`) al azul único y convocatorias espera Manrope en el h1.

## Verificado (local)

- Antes, en producción: 4 estilos de h1 (Manrope 800 negro 58 px; Manrope 700 12,8 px en catálogo y géneros;
  Instrument Serif 400 azul 23-95 px en ficha, autor, editorial y fijas). Después: los 14 h1 (7 páginas × 2 vistas)
  Manrope 800, 44 px escritorio / 29,8 px móvil, rgb(29,79,150).
- Un h1 por página: 0 fallos en las páginas versionadas y en 164 páginas descargadas de producción (catálogo, 40
  géneros, fichas, autores, editoriales, fijas). Ningún JS inserta h1.
- Auditoría Playwright de 4086 h2/h3/h4 en 179 páginas: los h2 de sección quedan en Manrope 800 / 30 px y los h3 en
  Manrope 700 / 20 px; en serif solo quedan títulos de tarjeta (excluidos a propósito).
- Pastilla: 48×48, azul único; visible en catálogo móvil por encima de la barra sin solaparla.
- Tests: test_un_solo_azul, test_telegram_fab, test_titulos_un_solo_h1 (estilo + detector), los 4 «antes de cada
  push», tokens de contraste (py y mjs), estados interactivos, tipografía, Manrope Display, fuentes offline, CSP de
  estilos en línea y CSP autónomas: verdes. `check-asset-versions --solo-versionado`: OK (ADR 0006: ?v= = huella).

## Capturas (antes = producción, después = local con el CSS nuevo)

`.ci/capturas/azul-titulos-2026-12-23/{antes,despues}-{portada,catalogo,ficha,autor,editorial,genero,fija}-{escritorio,movil}.jpg`
(1366×900 y 390×844). Las páginas generadas del «después» usan el HTML de producción servido con los assets de la rama
(la materialización completa no cabe en 10 min en local: se cortó en las 26 032 fichas).

## Pendiente / no comprobado

- Puerta previa: 557 contratos, delegados a Actions (norma: >50). `test_titulos_un_solo_h1` sobre el árbol
  materializado completo y `test-a11y-*-transversal` solo corren en Actions.
- **Baselines visuales** (`qa/visual-baselines/`, 24 PNG: home, recomendaciones, aviso legal, cuaderno, herramientas…)
  cambian con este diseño. Solo se capturan en CI: lanzado `visual-regression-qa.yml` con `capture_baseline=true` en
  la rama; falta descargar el artefacto `visual-baselines` y commitearlo (tarea del jefe o nueva). Hasta entonces la
  comparación tras fusionar en main dará rojo esperado.
- QA de navegador tras despliegue (ADR 0009): algún `qa/*-design-browser.mjs` puede afirmar tamaños o familias de
  h2 antiguos; revisar el pulso tras fusionar.
- Main estaba rojo al empujar («Contratos en main» run 51317202165, 3db13a5d, jobs todos 1/2 y 2/2; otro en curso).
- Fuera de alcance: `lecturas/` y la guía imprimible no son páginas v1 (sin la regla de títulos); tarjetas (p81).
