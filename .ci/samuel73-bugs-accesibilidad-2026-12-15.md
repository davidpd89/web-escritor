# samuel73 · bugs de accesibilidad y teclado (15/12/2026)

Recorrido `qa/accesibilidad-recorrido.mjs` (Playwright + axe-core, 390x844 táctil y 1280x800): 55 páginas × 2 perfiles = 110 medidas
(portada, catálogo páginas 1/2/7, 20 fichas, 4 autores, 4 editoriales, géneros, guías, 13 herramientas, atlas, accesibilidad, privacidad, 404).
Mide axe, consola, 4xx/5xx, imágenes sin alt, encabezados saltados, enlaces/botones sin nombre, ids duplicados, enlace de salto, h1, desbordes
y un Tab de 24 pasos (foco visible, trampas). Se midió contra el árbol del checkout principal (generado, sin tocarlo). Mínimo de 40 páginas: cumplido.

## Arreglados

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| axe `label-content-name-mismatch` (serious, WCAG 2.5.3): el título de la tarjeta (abreviado con «…») lleva un aria-label con el título completo y sin la abreviatura | `/recomendaciones/` y `/recomendaciones/pagina/2/`, axe en tarjetas con título largo («Los diarios de la boticaria (la novela…») | `build-reading-catalogue.py` (render de tarjeta) ponía `aria-label="{titulo} en Amazon (otra pestaña)"` aunque el texto visible es `card_title(b)`, más corto | `accessible_name_with_visible()`: si el texto visible no está en la etiqueta, va delante | `tests/test_catalogo_accesibilidad_tarjetas.py::EtiquetaConTextoVisible` |
| axe `landmark-unique` (moderate): 20+ regiones «Formatos y precios en Amazon» iguales por página | cualquier página del catálogo, axe | `format_box(compact=True)` emitía `<section aria-label>` por tarjeta | en tarjeta pasa a `<div role="group">` con el título del libro; la ficha conserva la región | `tests/test_catalogo_accesibilidad_tarjetas.py::FormatosSinLandmarkRepetido` |

Clase de fallo: «nombre accesible que no contiene el texto visible» y «landmark repetido por tarjeta». Buscado el mismo patrón: la línea de lista (`catalogue-list-book`, línea ~3528) lleva aria-label con el título completo pero axe no lo marca (texto visible = título completo).

## Comprobado y sin fallo
- Menú (`#explore-dialog`, `<dialog>`): abre con Enter, `aria-expanded` pasa a true y vuelve a false con Escape, el foco no se escapa en 40 Tab, el foco regresa al botón (móvil y escritorio, 3 tipos de página).
- Asistente: botón con aria-label que alterna, panel con `aria-labelledby`, Escape lo cierra y devuelve el foco al lanzador.
- Buscador del catálogo: región viva anuncia el recuento («Mostrando 1–96 de 2241 libros» → «5 libros» al buscar).
- Enlace «Saltar al contenido» entra en pantalla al enfocar (tiene transición de 180 ms: una medida inmediata lo ve fuera); portada con compuerta «Entrar» usable con teclado, el foco pasa a `main`.
- 404: sin violaciones axe, `h1` correcto. Sin encabezados saltados, ids duplicados, imágenes sin alt ni desbordes horizontales en las 55 páginas.

## Descartado (falso positivo de la medida)
- «Connecting to … violates connect-src 'none'» y «Applying inline style violates style-src»: los provoca axe-core al inyectarse; sin axe la consola está limpia. El script ya los filtra.
- `/lecturas/` sin enlace de salto: página fixture `noindex` donde `<main>` es lo primero; no hay nada que saltar.
- `catalogue-related__cover` «sin nombre»: duplicado decorativo con `aria-hidden="true" tabindex="-1"`; el enlace con nombre está al lado.
- `/cuaderno/herramientas-para-escritores/` 404: ruta que supuse mal (la guía vive en otra carpeta).

## Sin arreglar / anotado
- Contraste: axe no marcó contraste insuficiente en ninguna página (no hay nada que anotar de paleta).
- Las tarjetas del catálogo están en la zona de samuel70/PR #2302 (filtros-ui, toca `build-reading-catalogue.py` y `.js/.css` del catálogo). Mi cambio toca solo la función de etiqueta y `format_box`; si #2302 entra antes habrá que rebasar, sin conflicto lógico esperado.
- No he re-generado `recomendaciones/` (worktree ligero, la generación corre en CI). La verificación en navegador del arreglo se apoya en los tests del builder; conviene repasar con `node qa/accesibilidad-recorrido.mjs` tras el siguiente «Actualizar artefactos generados».

## Verificaciones
- `pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_catalogo_accesibilidad_tarjetas.py`: 42 passed.
- `pytest tests/test_reading_formats.py`: 17 passed.
- Sin tocar assets JS/CSS, workflows ni Cloudflare.

## Continuar
Prompt: «En web-escritor, tras fusionarse la PR samuel73/bugs-accesibilidad y regenerarse las páginas, ejecuta `SITE_ROOT=<árbol> node qa/accesibilidad-recorrido.mjs` y comprueba que axe ya no marca label-content-name-mismatch ni landmark-unique.»
