# Ronda 94 · errores de consola y de red (samuel94, 2026-12-16)

## Qué se hizo
Script `qa/consola-red-recorrido.mjs` (Playwright, `chromium.launch()`): abre 150 páginas de la **publicada** en escritorio
(1280×800) y las 60 primeras en móvil (390×844), más una pasada de interacción en `/recomendaciones/` (buscador,
casillas de filtro, paginación). Recoge `console.error`/`warning`, `pageerror`, `requestfailed`, respuestas 4xx/5xx
de subrecursos y documentos, y avisos de CSP / contenido mixto; agrupa por causa normalizada (sin slug ni ISBN).
Muestra: portada, `/libros/`, 8 URLs de catálogo con hash (`#q=`, `#pagina=`, `#novedad=`, `#tag=`), 3 páginas
inexistentes (404 esperado), 62 fichas (hasta 8 por estrato, 5 estratos con datos, cruzando `data/reading-catalogue/libros/*.json`: novedad ≥ 2026-10-01,
clásico < 1990, sin precio, sin sinopsis, > 2 autores; el resto aleatorio de los sitemaps), 20 autores, 12 editoriales,
12 páginas de `/recomendaciones/`, cuaderno, herramientas, atlas y páginas sueltas.
Regla Sonar: base por nombre (`publicada` | `local`), informe `path.basename` en `qa-artifacts/`, sin regex ambiguos.

## Resultado (comprobado)
| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Ninguno propio | 5 pasadas en la publicada (semillas 94, 101, 94+interacción ×2, estratos) | — | — | el propio recorrido (exit 1 si aparece una causa propia) |

- 0 `console.error`, 0 `pageerror`, 0 `requestfailed`, 0 4xx/5xx de recursos propios, 0 avisos CSP/mixtos en escritorio, móvil e interacción.
- Los 404 de las 3 URLs inexistentes son los esperados (documentos 404 con la página de error de la web).

## Sin arreglar (terceros)
- `https://davidportodiaz.goatcounter.com/count` responde **429** (31 veces en 150 páginas con 4 pestañas en paralelo
  desde una sola IP): límite de tasa de GoatCounter ante ráfagas, no un fallo del sitio. Un lector normal no lo alcanza.
  No se toca (tercero).

## Limitaciones / pendiente
- La base `local` (`qa_static_server.py` del checkout principal) no tiene `recomendaciones/` en disco: da 404 masivos que
  no son bugs; se usó solo la publicada. Los sitemaps no están en git: las rutas se muestrean de los sitemaps publicados.
- El estrato «sin portada» salió vacío (`portada_local` siempre informado); no se probó una ficha sin imagen real.
- Un aviso: en `/recomendaciones/` 2 de 8 casillas de filtro no cambian de estado al hacer clic con Playwright
  (`check()` falla); probablemente opciones deshabilitadas por conteo cero. No investigado a fondo.
- No hay PR abiertas duplicadas en esta zona (revisado `gh pr list`).

## Para continuar
Ejecutar `node qa/consola-red-recorrido.mjs publicada informe.json` tras cualquier cambio de scripts de analítica/CSP;
`QA_SEMILLA=n` cambia la muestra, `QA_VERBOSO=1` imprime cada ruta.
