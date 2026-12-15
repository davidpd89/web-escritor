# samuel72 · prueba exploratoria «lector real» (todo menos /recomendaciones/) — 2026-12-15

## Resultado

**No he encontrado ningún bug real reproducible en la zona.** Todo lo que los barridos marcaron al principio resultó ser
artefacto del propio banco de pruebas o de lo generado que falta en un worktree ligero (ver tabla). No he tocado
código de la web ni assets, así que no hay `?v=` que subir. Lo que entrego es el banco de recorridos en `qa/` como regresión.

## Cobertura (comprobada)

- Páginas distintas abiertas: ~85 (mapa del sitio + sitemap, hasta 12 por familia; sin `/recomendaciones/`, `/lab/`, auditor interno).
- Viewports: 390x844 táctil, 1280x800, 320x568, 844x390 apaisado y 768x1024 táctil (chromium.launch() sin opciones).
- Recorridos de interacción distintos: 66 en `recorrido_lector_interacciones.py` (menú x5 páginas x2 viewports, enlaces de menú/pie,
  lupa/asistente, 30 consultas pagefind, boletín vacío/inválido con red interceptada, 11 herramientas con texto real, filtros de
  eventos/ferias/premios/prensa/convocatorias/cuaderno, 404, PWA sin conexión) + radar de convocatorias a fondo (filtros,
  recuento vs tarjetas, vacío, hash/recarga/atrás) + 540 pulsaciones de botones + teclado (Tab x40 en 19 páginas).
- Comprobaciones por página: consola/pageerror, 4xx/5xx, `scrollWidth>clientWidth`, elementos fuera de pantalla, imágenes
  rotas, página vacía, h1 único. Resultado: **0 hallazgos reales** en los 5 viewports.
- Enlaces estáticos: 95 HTML del árbol (sin tests/docs) → 0 enlaces ni anclas rotos.
- Pagefind (índice parcial construido a mano con el CLI, sin /recomendaciones/): las 30 consultas dan resultados, los 3 primeros
  enlaces de cada una responden 200 y todos tienen título. Además, escribir «contador de palabras» en el asistente (móvil)
  muestra las fuentes en ~12 s (vía respaldo local, el Worker no está en local).
- PWA: service worker se registra, `/`, `/cuaderno/`, `/herramientas/` visitadas en línea se sirven con el servidor apagado, y una ruta
  no visitada cae en la página «Sin conexión».

## Falsos positivos descartados (con causa)

| Marca | Cómo se reproducía | Causa real | Acción |
|---|---|---|---|
| Scroll salta 300→0 al abrir/cerrar el menú | `locator.click()` en la cabecera | Playwright desplaza la página para llevar el botón a la vista; con toque real en sus coordenadas el scroll se conserva (300→300) y el foco vuelve al botón | Test usa toque/clic por coordenadas |
| Menú en escritorio de `/` «no abre» | Pulsar <0,8 s después de «Entrar» | La intro tarda ~0,8 s en irse (`.intro--leaving`, `html.intro-lock`); es la animación cinemática, no un fallo | Test espera 1,2 s |
| Radar «217 visibles y 66 tarjetas» | Marcar «vencidas» | Mi contador solo miraba el primer grid; las cerradas están en otra sección. 217 es correcto | Test cuenta `[data-radar-item]` |
| Radar «atrás» → 0 tarjetas | `go_back` más allá del inicio | Salía a `about:blank`; atrás/adelante de verdad restauran bien (`#q=novela` ↔ `&tipo=ayuda`) | Test corregido |
| Offline: ruta nueva muestra «Esta dirección no existe» | `context.set_offline(True)` | `set_offline` no afecta a las peticiones del service worker; apagando el servidor sale la página offline | Test apaga el servidor |
| 404 `/assets/page-order.generated.js`, `/editoriales/*`, `/recomendaciones/*` | cualquier página | Generados que el worktree ligero no tiene (el constructor del catálogo falla aquí por una portada ausente, zona de samuel70/71) | Esperable fuera de un árbol completo |
| «Botones inertes» (pie, FAQ, «Entrar», «Compartir») | barrido de botones | Pie y FAQ son `<details>` (se abren con toque directo, comprobado); «Entrar» ya estaba pulsado por el script; «Compartir» abre la hoja nativa o copia el enlace según el navegador; en escritorio los grupos del pie son siempre abiertos | Barrido queda como informe, no como contrato |
| `/clubes-de-lectura/` listado de directorio | URL puesta a mano | Es la carpeta sin `index.html`; ningún enlace del sitio apunta a ella | Ninguna |

## Sin arreglar / pendiente

- No he podido generar el árbol completo (carga del catálogo falla por una portada ausente), así que `/editoriales/` y el índice
  pagefind real (con /recomendaciones/) no se probaron aquí; el pagefind probado es parcial.
- Cobertura que sí queda por hacer: formularios con envío real al Worker de boletín (prohibido enviar datos reales), Turnstile, y
  rendimiento (LCP/CLS) — no eran objeto de esta ronda.
- Observación de relevancia, no bug: con «contador de palabras» el asistente pone antes el hub de herramientas que la página del contador.
- PR abiertas de otros que rozan zona (no duplicado): #2317 (guía de editoriales), #2314 (pie Anterior/Siguiente), #2311, #2306.

## Entregado

`qa/recorrido_lector.py` (rastreo multi-viewport + servidor con 404 y `.html` implícito), `qa/recorrido_lector_interacciones.py`,
`qa/recorrido_lector_radar.py`, `qa/recorrido_lector_botones.py`, `qa/recorrido_lector_foco.py`. Salen con 1 si hay hallazgos.
Uso: `python qa/recorrido_lector_interacciones.py` (necesita árbol generado y pagefind). Verificado: `pytest` de reparar_en_origen,
check_reading_data_cobertura, gh_listas y arbol_publicado → 48 pasan.

## Continuar

Prompt: «Repo web-escritor: lee .ci/samuel72-bugs-resto-2026-12-15.md; en un worktree completo (con generados y pagefind) ejecuta
qa/recorrido_lector_interacciones.py y qa/recorrido_lector.py y arregla en origen solo lo que salga real.»
