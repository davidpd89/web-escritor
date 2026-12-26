# Pestañas del catálogo al primer toque y CLS del panel Filtrar (26/12/2026)

Rama `perf/pestanas-medida-2026-12-26` (worktree `.worktrees/pestanas-medida`). PR: https://github.com/davidpd89/web-escritor/pull/3191 (sin auto-merge, marcada «NO FUSIONAR» hasta que la revise la sesión que la encargó).

## Problema

El recorrido móvil (`qa/recorrido-bugs-movil.mjs`, registro `%LOCALAPPDATA%/web-escritor-recorrido/recorrido.log`)
avisó el 24 y el 25/12 de pestañas lentas al primer toque («todos» 11.197 ms, «próximos» 5.745-8.834 ms,
«novedades» 4.446-6.207 ms) y el 24/12 de CLS 0,53-0,67 en `dialog#catalogue-refine`, con el PC muy cargado.

## Causa (separada)

Medido con `qa/medir-pestanas-movil.mjs` (nuevo): Pixel 7, CPU 4x, red fija por CDP, contexto nuevo (caché fría)
en cada pasada, 5 pasadas por pestaña, toque a los 800 ms de `load` como el recorrido.

1. **De la web (arreglado):** al tocar una pestaña se descarga el índice del catálogo entero (26.268 libros, 2 MB,
   505 KB con zstd) y el HTML de 2 páginas estáticas (`/pagina/N/`, 50-70 KB) con las 48 tarjetas a pintar. Las
   páginas llegaban a los ~2,4 s (4G) pero las tarjetas no se pintaban hasta acabar los recuentos del panel Filtrar
   (~2,4 s más con CPU 4x): el recuento cedía con `scheduler.yield`, cuya continuación pasa por delante de las
   respuestas de red. Arreglo: mientras hay tarjetas pintándose (`data-catalogue-painting`) el recuento cede con
   `setTimeout` (`yieldBehindPaint`, `assets/reading-catalogue.js`). Sin pintura pendiente sigue `scheduler.yield`.
2. **De la medida (arreglado):** el recorrido esperaba también a los recuentos del panel (LISTO; el panel está
   cerrado en el móvil), sumaba 600 ms de pausa y el sondeo de Playwright, sin limitar nada y con el PC cargado.
   Sin limitar y con el PC tranquilo, la web publicada da 0,3-1,1 s. Ahora `tardo` lo apunta la página en el frame
   en que la vista se ve pintada y va con la carga del PC (os.cpus); por encima del 75 % se repite una vez y, si sigue
   cargado, se anota «AVISO no fiable» sin contar como bug. Nuevo `QA_SOLO=pestanas` y `QA_JS=ruta.js`.
3. **Suelo que queda (no arreglado, decisión de arquitectura):** con 1,6 Mbit/s el índice entero son ~2,6 s de red
   antes de poder filtrar. Reducirlo (índice por vista, primera página precalculada…) cambia el diseño de datos.
4. **CLS del panel:** ya lo arregló #2890 (24/12 10:19, panel con alto fijo), después del recorrido de las 07:24 del
   24/12. El 25/12 ya no salió `cls-sesion`. Hoy, `qa/panel-filtrar-cls.mjs publicada`: CLS del borde del panel
   0,000 en Pixel 7, iPhone 13, 320 px y apaisado (0,001-0,020 dentro del panel, botón «Ver N libros»), y el
   recorrido completo nuevo contra la publicada: 0 hallazgos (sin `cls-sesion`). La comparación con la hoja previa a
   #2890 no vale: ya no casa con el HTML actual (el conmutador queda tapado y la prueba no llega al panel).

## Tabla antes / después

**4g-lento** (RTT 150 ms, 1,6 Mbit/s bajada, 750 kbit/s subida; CPU 4x; Pixel 7; 5 pasadas; toque a los 800 ms de `load`). Mediana / máximo en ms:

| pestaña | versión | vista pintada | con panel (LISTO) | red crítica | tras la red | análisis JSON | tareas largas | KB críticos | pág. HTML |
|---|---|---|---|---|---|---|---|---|---|
| proximos | antes | 6561 / 7761 | 6561 / 7761 | 4875 | 1693 | 104 | 1790 | 554 | 2 |
| proximos | después | 4772 / 4928 | 6537 / 6672 | 4688 | 84 | 89 | 1403 | 554 | 2 |
| novedades | antes | 4162 / 4841 | 7412 / 10074 | 2847 | 1304 | 90 | 1179 | 505 | 0 |
| novedades | después | 4046 / 4141 | 7312 / 7541 | 2834 | 1229 | 83 | 1136 | 505 | 0 |
| todos | antes | 6693 / 8540 | 6693 / 8540 | 4708 | 2094 | 100 | 1472 | 575 | 2 |
| todos | después | 5086 / 5759 | 7310 / 8376 | 4940 | 119 | 117 | 1478 | 575 | 2 |

**4g** (RTT 60 ms, 9 Mbit/s bajada, 1,5 Mbit/s subida; CPU 4x; Pixel 7; 5 pasadas; toque a los 800 ms de `load`). Mediana / máximo en ms:

| pestaña | versión | vista pintada | con panel (LISTO) | red crítica | tras la red | análisis JSON | tareas largas | KB críticos | pág. HTML |
|---|---|---|---|---|---|---|---|---|---|
| proximos | antes | 4040 / 5640 | 4040 / 5640 | 2187 | 1852 | 93 | 1442 | 554 | 2 |
| proximos | después | 2633 / 3143 | 5306 / 6583 | 2487 | 120 | 107 | 1562 | 554 | 2 |
| novedades | antes | 1728 / 2169 | 5478 / 7102 | 604 | 1144 | 69 | 890 | 505 | 0 |
| novedades | después | 2014 / 3621 | 5247 / 9471 | 620 | 1384 | 103 | 1107 | 505 | 0 |
| todos | antes | 4719 / 7370 | 4719 / 7370 | 2172 | 2684 | 85 | 1491 | 575 | 2 |
| todos | después | 2722 / 3037 | 6316 / 7136 | 2473 | 94 | 99 | 1835 | 575 | 2 |

Carga del PC (WMI) al empezar/acabar cada tanda: 4G lento antes 21/24 %, después 29/13 %; 4G antes 29/56 %, después 63/38 %. Sin service worker ni QUIC en la medida (sus fetch escapan a la red limitada de CDP). «Novedades» no pide páginas y no pasa por el cambio: su diferencia en 4G es ruido con el PC al 56-63 %. «Tras la red» = vista pintada − fin de la última respuesta crítica.

## Pruebas

- `node --test tests/test-catalogo-trozos.mjs`: 8/8 con el código nuevo; con `assets/reading-catalogue.js` de
  origin/main falla «con tarjetas pintándose, los recuentos del panel dejan pasar la respuesta de su página».
- `python -m pytest tests/test_recorrido_pestanas_medida.py`: 2/2; con el recorrido de origin/main, 2 fallos.
- Capturas de móvil (Pixel 7) de las tres pestañas ya asentadas, JS de origin/main contra JS nuevo sobre la misma
  web publicada: idénticas píxel a píxel (PIL `ImageChops.difference(...).getbbox() is None`).
- `QA_SOLO=pestanas` y recorrido completo contra la publicada: 0 hallazgos.

## Pendiente

- Verlo en la web publicada tras el despliegue (`QA_SOLO=pestanas node qa/recorrido-bugs-movil.mjs publicada`).
- Tamaño del índice (505 KB) y ~1 s de JS antes de pedir las páginas con CPU 4x: decisión de David si se ataca.

## Continuidad (26/12, 08:30)

- La sesión anterior (log `20261226-064435-401-portodiaz-40332.log`) se quedó parada con los cambios preparados sin commit.
  Retomada: sin locks rancios (`build-pesado.lock` no existía), commit rebasado sobre origin/main (sin cambios en los ficheros tocados), push y PR #3191.
- Comprobado de nuevo antes del push: capturas antes/después idénticas, `test-catalogo-trozos.mjs` 8/8, pytest 64 en verde
  (recorrido nuevo + pruebas obligatorias antes del push), «Contratos en main tras fusionar» en verde (05:56).
- `puerta_previa.py`: 4 contratos locales no se pueden correr sin construir el catálogo (runtime-scoping, performance-budget-coverage,
  ci-content-lane, reading-catalogue): los cubre Actions. Veredicto de CI de #3191: pendiente.
